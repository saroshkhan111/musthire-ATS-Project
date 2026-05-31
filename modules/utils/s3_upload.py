import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, Optional

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException, UploadFile

from core.config import settings
from core.responses import ErrorMessage

logger = logging.getLogger(__name__)


class S3UploadService:
    """Upload/download storage using AWS S3 only (boto3). Configure BUCKET_NAME / S3_BUCKET_NAME and AWS credentials."""

    def __init__(self):
        self.bucket_name = (settings.BUCKET_NAME or settings.S3_BUCKET_NAME or "").strip()
        try:
            if settings.LOCAL:
                try:
                    self.session = boto3.Session(profile_name="Common")
                    logger.info("Using AWS profile 'Common' for S3.")
                except Exception:
                    logger.warning("AWS profile 'Common' not found. Using .env AWS credentials.")
                    self.session = boto3.Session(
                        aws_access_key_id=settings.AWS_ACCESS_KEY,
                        aws_secret_access_key=settings.AWS_SECRET_KEY,
                        aws_session_token=settings.AWS_TOKEN or None,
                        region_name=settings.AWS_REGION or "ap-northeast-2",
                    )
            else:
                self.session = boto3.Session(region_name=settings.AWS_REGION or "ap-northeast-2")
            self.s3_client = self.session.client("s3")
        except Exception as e:
            logger.error("Failed to initialize S3 session: %s", e)
            raise

    async def upload_resume(self, file: UploadFile, user_id: str, resume_id: Optional[str] = None) -> str:
        """Upload resume to S3. If resume_id is provided, uses key resumes/{user_id}/{resume_id}.pdf for multiple resumes."""
        allowed_types = {
            'application/pdf': '.pdf',
            'application/x-pdf': '.pdf',
            'application/msword': '.doc',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx'
        }

        raw_mime = (file.content_type or "").split(";")[0].strip().lower()
        if raw_mime not in allowed_types:
            raise HTTPException(status_code=400, detail=ErrorMessage.INVALID_FILE_TYPE)

        file_extension = allowed_types[raw_mime]
        if resume_id:
            unique_filename = f"resumes/{user_id}/{resume_id}{file_extension}"
        else:
            unique_filename = f"resumes/{user_id}{file_extension}"

        try:
            file.file.seek(0)
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.upload_fileobj(
                    Fileobj=file.file,
                    Bucket=self.bucket_name,
                    Key=unique_filename,
                    ExtraArgs={
                        "ContentType": raw_mime,
                        "Metadata": {
                            "user_id": user_id,
                            "original_filename": file.filename,
                            "upload_timestamp": datetime.utcnow().isoformat()
                        }
                    }
                )
            )
            logger.info(f"Resume uploaded successfully: {unique_filename}")
            base = f"https://{settings.ENV.lower()}-api-hiring.must.company/candidates/get-candidate-resume/{user_id}"
            if resume_id:
                return f"{base}?resume_id={resume_id}"
            return base
        except Exception as e:
            logger.error(f"Unexpected error during resume upload: {str(e)}")
            return ""

    async def upload_audio(self, audio_bytes: bytes, application_id: str, interview_id: str, audio_id: str) -> str:
        allowed_types = {
            'audio/mpeg': '.mp3',
            'audio/mp3': '.mp3',
            'audio/wav': '.wav',
            'audio/x-wav': '.wav',
            'audio/m4a': '.m4a',
            'audio/x-m4a': '.m4a',
        }

        # Default to mp3 (FastAPI often doesn't provide mime type for bytes)
        file_extension = '.mp3'


        key = f"audio_answers/{application_id}/{interview_id}/{audio_id}{file_extension}"

        try:
            loop = asyncio.get_event_loop()

            # Upload bytes using run_in_executor
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.put_object(
                    Bucket=self.bucket_name,
                    Key=key,
                    Body=audio_bytes,
                    ContentType="audio/mpeg"
                )
            )

            return f"https://{settings.ENV.lower()}-api-hiring.must.company/{key}"

        except Exception as e:
            logger.error(f"Error uploading audio: {e}")
            raise HTTPException(status_code=500, detail=ErrorMessage.UPLOAD_FAILED)
    




# ===============================================================================================

    async def get_file_object(self, user_id: str, resume_id: Optional[str] = None, file_extension: str = ".pdf", expires_in: int = 3600) -> Dict[str, Any]:
        """Get resume file from S3. If resume_id provided, key is resumes/{user_id}/{resume_id}{ext}; else legacy resumes/{user_id}.pdf.
        If key with resume_id is not found (e.g. migrated resume still at legacy key), falls back to legacy key."""
        file_key = f"resumes/{user_id}/{resume_id}{file_extension}" if resume_id else f"resumes/{user_id}.pdf"
        loop = asyncio.get_event_loop()
        try:
            file_object = await loop.run_in_executor(
                None,
                lambda: self.s3_client.get_object(Bucket=self.bucket_name, Key=file_key)
            )
            logger.info(f"File object: {file_object}")
            return file_object
        except ClientError as e:
            error_code = (e.response or {}).get("Error", {}).get("Code", "")
            if resume_id and error_code in ("NoSuchKey", "404"):
                legacy_key = f"resumes/{user_id}.pdf"
                try:
                    file_object = await loop.run_in_executor(
                        None,
                        lambda: self.s3_client.get_object(Bucket=self.bucket_name, Key=legacy_key)
                    )
                    logger.info(f"Resume served from legacy key: {legacy_key}")
                    return file_object
                except ClientError:
                    pass
            logger.error(f"Failed to generate presigned URL: {str(e)}")
            raise HTTPException(
                status_code=400,
                detail="Failed to generate access URL for resume."
            )

    async def count_resumes(self, user_id: str) -> int:
        """Count resumes for a user. Matches legacy key resumes/{user_id}.pdf and prefix resumes/{user_id}/."""
        try:
            prefix = f"resumes/{user_id}"
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.s3_client.list_objects_v2(
                    Bucket=self.bucket_name,
                    Prefix=prefix,
                    MaxKeys=10,
                )
            )
            count = len(response.get("Contents") or [])
            return count
        except ClientError as e:
            logger.error(f"Failed to count resumes from S3: {str(e)}")
            return 0

    async def delete_resume(self, user_id: str, resume_id: Optional[str] = None, file_extension: str = ".pdf") -> bool:
        """Delete resume from S3. If resume_id provided, deletes resumes/{user_id}/{resume_id}{ext}; else legacy key."""
        try:
            if resume_id:
                file_key = f"resumes/{user_id}/{resume_id}{file_extension}"
            else:
                file_key = f"resumes/{user_id}.pdf"
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.delete_object(Bucket=self.bucket_name, Key=file_key)
            )
            logger.info(f"Resume deleted successfully: {file_key}")
            return True
        except ClientError as e:
            logger.error(f"Failed to delete resume from S3: {str(e)}")
            return False

                
    async def upload_profile_image(self, file: UploadFile, user_id: str) -> str:
        try:
            # Validate file type
            allowed_types = {
                'image/jpeg': '.jpg',
                'image/png': '.png',
                'image/gif': '.gif'
            }
            
            if file.content_type not in allowed_types:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid file type. Only JPG, PNG, and GIF files are allowed."
                )

            # Validate file size (max 5MB)
            file_content = await file.read()
            if len(file_content) > 5 * 1024 * 1024:  # 5MB
                raise HTTPException(
                    status_code=400,
                    detail="File size too large. Maximum size is 5MB."
                )

            # Generate unique filename

            file_extension = allowed_types[file.content_type]
            unique_filename = f"profile_images/{user_id}{file_extension}"


            # Upload to S3
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    None,
                    lambda: self.s3_client.put_object(
                        Bucket=self.bucket_name,
                        Key=unique_filename,
                        Body=file_content,
                        ContentType=file.content_type,
                        Metadata={
                            'user_id': user_id,
                            'original_filename': file.filename,
                            'upload_timestamp': datetime.utcnow().isoformat()
                        }
                    )
                )

                logger.info(f"Profile image uploaded successfully: {unique_filename}")
                #return presigned url for browser access
                return await self.get_profile_image_presigned_url(user_id)

            except ClientError as e:
                logger.error(f"Failed to upload profile image to S3: {str(e)}")
                raise HTTPException(
                    status_code=400,
                    detail="Failed to upload profile image to storage."
                )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Unexpected error during profile image upload: {str(e)}")
            raise HTTPException(
                status_code=400,
                detail="An unexpected error occurred during profile image upload."
            )
    async def get_profile_image_presigned_url(self, user_id: str, expires_in: int = 3 * 24 * 3600) -> str:
        try:
            file_key = f"profile_images/{user_id}.jpg"
            loop = asyncio.get_event_loop()
            file_object = await loop.run_in_executor(
                None,
                lambda: self.s3_client.get_object(Bucket=self.bucket_name, Key=file_key)
            )
            logger.info(f"Presigned URL: {file_object}")
            return file_object
        except ClientError as e:
            logger.error(f"Failed to generate presigned URL: {str(e)}")
            raise HTTPException(
                status_code=400,
                detail="Failed to generate access URL for profile image."
            )

    async def delete_profile_image(self, user_id: str) -> bool:
        try:
            file_key = f"profile_images/{user_id}.jpg"
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.delete_object(Bucket=self.bucket_name, Key=file_key)
            )
            logger.info(f"Profile image deleted successfully: {file_key}")
            return True
        except ClientError as e:
            logger.error(f"Failed to delete profile image from S3: {str(e)}")
            return False

    async def start_multipart_upload(self, user_id: str, file_name: str, content_type: str) -> dict:
        """
        Start a multipart upload session for large files.
        Returns upload_id and file_key needed for subsequent chunk uploads.
        """
        allowed_types = {
            'application/pdf': '.pdf',
            'application/msword': '.doc',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx'
        }

        if content_type not in allowed_types:
            raise HTTPException(
                status_code=400, 
                detail="Invalid file type. Only PDF, DOC, and DOCX files are allowed."
            )

        file_extension = allowed_types[content_type]
        file_key = f"resumes/{user_id}{file_extension}"

        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.s3_client.create_multipart_upload(
                    Bucket=self.bucket_name,
                    Key=file_key,
                    ContentType=content_type,
                    Metadata={
                        "user_id": user_id,
                        "original_filename": file_name,
                        "upload_timestamp": datetime.utcnow().isoformat()
                    }
                )
            )

            logger.info(f"Multipart upload initiated for user {user_id}, upload_id: {response['UploadId']}")
            return {
                "upload_id": response["UploadId"],
                "file_key": file_key
            }

        except ClientError as e:
            logger.error(f"Failed to initiate multipart upload: {str(e)}")
            raise HTTPException(status_code=500, detail=ErrorMessage.UPLOAD_SESSION_FAILED)

    async def upload_chunk(self, file_key: str, upload_id: str, chunk_number: int, chunk_data: bytes) -> dict:
        """
        Upload a single chunk of the file.
        Returns ETag needed for completing the multipart upload.
        """
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.s3_client.upload_part(
                    Bucket=self.bucket_name,
                    Key=file_key,
                    UploadId=upload_id,
                    PartNumber=chunk_number,
                    Body=chunk_data
                )
            )

            logger.info(f"Chunk {chunk_number} uploaded for {file_key}")
            return {
                "chunk_number": chunk_number,
                "etag": response["ETag"]
            }

        except ClientError as e:
            logger.error(f"Failed to upload chunk {chunk_number}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to upload chunk {chunk_number}")

    async def complete_multipart_upload(self, file_key: str, upload_id: str, parts: list, user_id: str) -> str:
        """
        Complete the multipart upload by combining all chunks.
        Returns the final resume URL.
        """
        try:
            sorted_parts = sorted(parts, key=lambda x: x["PartNumber"])

            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.complete_multipart_upload(
                    Bucket=self.bucket_name,
                    Key=file_key,
                    UploadId=upload_id,
                    MultipartUpload={"Parts": sorted_parts}
                )
            )

            logger.info(f"Multipart upload completed for {file_key}")
            return f"https://{settings.ENV.lower()}-api-hiring.must.company/candidates/get-candidate-resume/{user_id}"

        except ClientError as e:
            logger.error(f"Failed to complete multipart upload: {str(e)}")
            raise HTTPException(status_code=500, detail=ErrorMessage.UPLOAD_COMPLETION_FAILED)

    async def abort_multipart_upload(self, file_key: str, upload_id: str) -> bool:
        """
        Cancel an in-progress multipart upload and cleanup.
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.abort_multipart_upload(
                    Bucket=self.bucket_name,
                    Key=file_key,
                    UploadId=upload_id
                )
            )

            logger.info(f"Multipart upload aborted for {file_key}")
            return True

        except ClientError as e:
            logger.error(f"Failed to abort multipart upload: {str(e)}")
            return False


# Create singleton instance
s3_upload_service = S3UploadService()
