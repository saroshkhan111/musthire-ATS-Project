import logging

import boto3
from core.config import settings

logger = logging.getLogger(__name__)


class Dynamodb:
    def __init__(self, region_name):
        if settings.LOCAL:
            logger.debug("DynamoDB client using explicit credentials (local)")
            self.resource = boto3.resource(
                "dynamodb", 
                region_name=region_name,
                aws_access_key_id=settings.AWS_ACCESS_KEY,
                aws_secret_access_key=settings.AWS_SECRET_KEY,
                aws_session_token=settings.AWS_TOKEN
            )
            self.client = boto3.client(
                "dynamodb", 
                region_name=region_name,
                aws_access_key_id=settings.AWS_ACCESS_KEY,
                aws_secret_access_key=settings.AWS_SECRET_KEY,
                aws_session_token=settings.AWS_TOKEN
            )
        else:
            
            self.resource = boto3.resource("dynamodb", region_name=region_name)
            self.client = boto3.client("dynamodb", region_name=region_name)
