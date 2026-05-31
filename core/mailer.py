"""
Email service for sending interview invitations.
Handles email template generation and delivery.
"""

from datetime import datetime
from typing import Optional
import html

from core.timezone import INTERVIEW_EMAIL_IANA, format_for_email, now_utc

from db.postgresql import execute_db_action, async_execute_db_action
from core.schemas import ServiceResult
from modules.utils.email import send_email
from core.config import settings
from modules.interviews.schemas import format_interview_type_label
from fastapi import HTTPException


async def send_rejection_email(
    application_id: str,
    candidate_feedback: str,
):
    """Send rejection email to the candidate."""

    # ------------------------------------------------------------------
    # Fetch application info (candidate + job)
    # ------------------------------------------------------------------
    application_result = await async_execute_db_action(
        """
        SELECT 
            c.email AS candidate_email,
            j.title AS job_title,
            TRIM(CONCAT(COALESCE(c.first_name, ''), ' ', COALESCE(c.last_name, ''))) AS candidate_name
        FROM mh_applications a
        INNER JOIN mh_candidates c ON a.candidate_id = c.id
        LEFT JOIN mh_jobs j ON a.job_id = j.id
        WHERE a.id = %s
        """,
        (application_id,),
        fetchone=True,
        ServiceResult=ServiceResult
    )

    if not application_result.success or not application_result.data:
        raise HTTPException(status_code=404, detail=f"Application with the ID= {application_id} not found")

    candidate_name = (application_result.data.get("candidate_name") or "").strip()
    job_title = application_result.data.get("job_title")
    candidate_email = application_result.data.get("candidate_email")

    if not candidate_email:
        raise HTTPException(status_code=404, detail=f"No candidate email found for application with the ID= {application_id}")

    subject = (
        f"Application Update - {html.escape(job_title)}"
        if job_title else
        "Application Update"
    )

    safe_name = html.escape(candidate_name or "Candidate")
    safe_job = html.escape(job_title) if job_title else ""

    feedback_block = f"""
    <div style="background:#f4f6f8;padding:12px 16px;border-left:4px solid #2c3e50;margin:16px 0;border-radius:4px;">
    <strong style="color:#2c3e50;">Feedback:</strong>
    <p style="margin:8px 0 0;font-size:15px;color:#2c3e50;line-height:1.5;">
        {html.escape(candidate_feedback)}
    </p>
    </div>
    """ if candidate_feedback and candidate_feedback.strip() else ""

    rejection_content = f"""
    <div style="max-width:600px;margin:0 auto;font-family:Arial,sans-serif;background:#f9fafb;padding:20px;">

    <div style="background:#2c3e50;color:#ffffff;padding:16px 20px;border-radius:8px 8px 0 0;">
        <h2 style="margin:0;font-size:20px;">Application Update</h2>
    </div>

    <div style="background:#ffffff;padding:24px;border:1px solid #eee;border-top:none;border-radius:0 0 8px 8px;">

        <p style="margin:0 0 16px;font-size:16px;color:#2c3e50;">
        <strong>Hi {safe_name},</strong>
        </p>

        <p style="margin:0 0 16px;font-size:16px;color:#2c3e50;line-height:1.6;">
        Thank you for your interest in the <strong>{safe_job}</strong> position and for taking the time to apply.
        </p>

        <p style="margin:0 0 16px;font-size:16px;color:#2c3e50;line-height:1.6;">
        After carefully reviewing your application, we regret to inform you that we will not be progressing with your candidacy at this stage.
        </p>

        {feedback_block}

        <p style="margin:20px 0 0;font-size:16px;color:#2c3e50;line-height:1.6;">
        We encourage you to apply for future roles that match your experience. 
        If you have any questions, feel free to reply to reach out to us.
        </p>

        <p style="margin:20px 0 0;font-size:16px;color:#2c3e50;line-height:1.6;">
        We appreciate your time and interest in our company and wish you success in your job search.
        </p>

        <p style="margin:24px 0 0;font-size:16px;color:#2c3e50;">
        Best regards,<br/>
        <strong>MUST Company</strong>
        </p>

    </div>
    </div>
    """

    await send_email(candidate_email, subject, rejection_content)


async def send_invitation_email(
    application_id: str,
    accept_url: Optional[str] = None,
    decline_url: Optional[str] = None,
    interview_date_utc: Optional[datetime] = None,
    timezone_name: str = INTERVIEW_EMAIL_IANA,
    email_times: Optional[dict] = None,
    interview_type: Optional[str] = None,
    duration: Optional[int] = None,
    meeting_link: Optional[str] = None,
    notes: Optional[str] = None,
):
    """Send interview invitation email with user-provided details."""

    # ------------------------------------------------------------------
    # Fetch application info (candidate + job)
    # ------------------------------------------------------------------
    application_result = await async_execute_db_action(
        """
        SELECT *, j.title AS job_title,
               TRIM(CONCAT(COALESCE(c.first_name, ''), ' ', COALESCE(c.last_name, ''))) AS candidate_name
        FROM mh_applications a
        LEFT JOIN mh_users u ON a.user_id = u.id
        LEFT JOIN mh_candidates c ON a.candidate_id = c.id
        LEFT JOIN mh_jobs j ON a.job_id = j.id
        WHERE a.id = %s
        """,
        (application_id,),
        fetchone=True,
        ServiceResult=ServiceResult
    )

    if not application_result.success or not application_result.data:
        raise ValueError(f"Application {application_id} not found.")

    application_email = (
        application_result.data.get("email-2")
        or application_result.data.get("email")
    )

    candidate_name = (application_result.data.get("candidate_name") or "").strip()

    job_title = application_result.data.get("job_title") or "the position"

    # ------------------------------------------------------------------
    # Normalize interview values
    # ------------------------------------------------------------------
    interview_type_label = format_interview_type_label(interview_type)
    interview_date_utc = interview_date_utc or now_utc()
    duration = duration or 30
    meeting_link = meeting_link or ""

    safe_notes = html.escape(notes) if notes else None

    # Convert UTC to the requested display timezone only for email rendering.
    email_times = email_times or format_for_email(
        interview_date_utc,
        timezone_name,
    )
    local_time_str = email_times["local_str"]
    utc_time_str = email_times["utc_str"]

    # ------------------------------------------------------------------
    # Interview details HTML
    # ------------------------------------------------------------------
    details_html = f"""
    <div style="background:#f8f9fa;border-left:4px solid #1a73e8;
                padding:20px;margin:24px 0;border-radius:4px;">
        <h3 style="margin:0 0 16px;font-size:18px;color:#1a73e8;">
            Interview Details
        </h3>
        <table style="width:100%;border-collapse:collapse;">
            <tr>
                <td style="padding:8px 0;color:#5f6368;width:140px;">Date &amp; Time:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    {local_time_str}<br>
                    <span style="color:#5f6368;font-size:13px;">{utc_time_str}</span>
                </td>
            </tr>
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Duration:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    {duration} minutes
                </td>
            </tr>
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Type:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    {interview_type_label}
                </td>
            </tr>
    """

    if meeting_link:
        details_html += f"""
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Meeting Link:</td>
                <td style="padding:8px 0;">
                    <a href="{meeting_link}" style="color:#1a73e8;text-decoration:none;">
                        {meeting_link}
                    </a>
                </td>
            </tr>
        """
    else:
        details_html += """
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Meeting Link:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    Not set yet — you may receive a separate calendar invite with a video link,
                    or ask HR to enable Google Calendar integration for automatic Meet links.
                </td>
            </tr>
        """

    if safe_notes:
        details_html += f"""
            <tr>
                <td style="padding:8px 0;color:#5f6368;">
                    Notes:
                </td>
                <td style="padding:8px 0;color:#202124;font-weight:500;
                           white-space:pre-line;">
                    {safe_notes}
                </td>
            </tr>
        """

    details_html += """
        </table>
    </div>
    """

    # ------------------------------------------------------------------
    # Intro (above main content): shortlisted + invite to interview
    # ------------------------------------------------------------------
    display_name = candidate_name or "Candidate"
    safe_candidate_name = html.escape(display_name)
    safe_job_title = html.escape(job_title)
    intro_html = f"""
    <p style="margin:0 0 16px;font-size:16px;line-height:1.6;color:#2c3e50;">
        <strong>Hi {safe_candidate_name},</strong>
    </p>
    <p style="margin:0 0 16px;font-size:16px;line-height:1.6;color:#2c3e50;">
        We are pleased to inform you that you have been shortlisted for the {safe_job_title}, and we would like to invite you to proceed to the interview stage of our recruitment process. The interview will give us the opportunity to learn more about your background, skills, and experience, as well as to share additional details about the role and our team at MUST Company.
    </p>
    
    """

    # ------------------------------------------------------------------
    # Message body: intro + details + confirmation (below)
    # ------------------------------------------------------------------
    message = intro_html + details_html + """
    <p style="margin:24px 0 0;font-size:16px;line-height:1.6;color:#2c3e50;">
        Please confirm your availability by clicking one of the buttons below.
        We look forward to speaking with you.
    </p>
    """

    # ------------------------------------------------------------------
    # Action buttons
    # ------------------------------------------------------------------
    buttons_html = ""
    if accept_url:
        buttons_html += (
            f'<a href="{accept_url}" '  
            f'style="display:inline-block;background:#34a853;color:#fff;'
            f'padding:14px 32px;border-radius:4px;margin-right:12px;'
            f'text-decoration:none;font-weight:500;">Accept Invitation</a>'
        )

    if decline_url:
        buttons_html += (
            f'<a href="{decline_url}" '
            f'style="display:inline-block;background:#ea4335;color:#fff;'
            f'padding:14px 32px;border-radius:4px;'
            f'text-decoration:none;font-weight:500;">Decline Invitation</a>'
        )

    if not buttons_html:
        buttons_html = (
            '<p style="color:#5f6368;font-size:14px;">'
            'Please contact HR to confirm your availability.'
            '</p>'
        )

    # ------------------------------------------------------------------
    # Final HTML
    # ------------------------------------------------------------------
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>{interview_type_label} Interview - {job_title}</title>
    </head>
    <body style="background:#f5f5f5;font-family:Arial,sans-serif;">
        <table width="100%" cellpadding="0" cellspacing="0">
            <tr>
                <td align="center" style="padding:24px;">
                    <table width="600" style="background:#fff;border-radius:8px;">
                        <tr>
                            <td style="background:#1a73e8;padding:32px;text-align:center;">
                                <h1 style="color:#fff;margin:0;">
                                    {interview_type_label} Interview Invitation
                                </h1>
                            </td>
                        </tr>
                        <tr>
                            <td style="padding:40px;">
                                {message}
                                <div style="text-align:center;margin:32px 0;">
                                    {buttons_html}
                                </div>
                            </td>
                        </tr>
                        <tr>
                            <td style="background:#f8f9fa;padding:20px;text-align:center;
                                       font-size:12px;color:#5f6368;">
                                © 2026 MUST Company. All rights reserved.
                            </td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """

    # ------------------------------------------------------------------
    # Subject + send
    # ------------------------------------------------------------------
    subject = f"{interview_type_label} Interview Invitation - {job_title}"
    await send_email(application_email, subject, html_content)


async def send_interview_updated_email(
    application_id: str,
    accept_url: Optional[str] = None,
    decline_url: Optional[str] = None,
    interview_date_utc: Optional[datetime] = None,
    timezone_name: str = INTERVIEW_EMAIL_IANA,
    email_times: Optional[dict] = None,
    interview_type: Optional[str] = None,
    duration: Optional[int] = None,
    meeting_link: Optional[str] = None,
    notes: Optional[str] = None,
):
    """Send interview updated email with same details as invitation, plus 'Your interview is updated.'"""

    # ------------------------------------------------------------------
    # Fetch application info (candidate + job)
    # ------------------------------------------------------------------
    application_result = execute_db_action(
        """
        SELECT *, j.title AS job_title
        FROM mh_applications a
        LEFT JOIN mh_users u ON a.user_id = u.id
        LEFT JOIN mh_candidates c ON a.candidate_id = c.id
        LEFT JOIN mh_jobs j ON a.job_id = j.id
        WHERE a.id = %s
        """,
        (application_id,),
        fetchone=True,
        ServiceResult=ServiceResult
    )

    if not application_result.success or not application_result.data:
        raise ValueError(f"Application {application_id} not found.")

    application_email = (
        application_result.data.get("email-2")
        or application_result.data.get("email")
    )

    job_title = application_result.data.get("job_title") or "the position"

    # ------------------------------------------------------------------
    # Normalize interview values
    # ------------------------------------------------------------------
    interview_type_label = format_interview_type_label(interview_type)
    interview_date_utc = interview_date_utc or now_utc()
    duration = duration or 30
    meeting_link = meeting_link or ""

    safe_notes = html.escape(notes) if notes else None

    # Convert UTC to the requested display timezone only for email rendering.
    email_times = email_times or format_for_email(
        interview_date_utc,
        timezone_name,
    )
    local_time_str = email_times["local_str"]
    utc_time_str = email_times["utc_str"]

    # ------------------------------------------------------------------
    # Interview details HTML (same as invitation)
    # ------------------------------------------------------------------
    details_html = f"""
    <div style="background:#f8f9fa;border-left:4px solid #1a73e8;
                padding:20px;margin:24px 0;border-radius:4px;">
        <h3 style="margin:0 0 16px;font-size:18px;color:#1a73e8;">
            Interview Details
        </h3>
        <table style="width:100%;border-collapse:collapse;">
            <tr>
                <td style="padding:8px 0;color:#5f6368;width:140px;">Date &amp; Time:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    {local_time_str}<br>
                    <span style="color:#5f6368;font-size:13px;">{utc_time_str}</span>
                </td>
            </tr>
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Duration:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    {duration} minutes
                </td>
            </tr>
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Type:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    {interview_type_label}
                </td>
            </tr>
    """

    if meeting_link:
        details_html += f"""
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Meeting Link:</td>
                <td style="padding:8px 0;">
                    <a href="{meeting_link}" style="color:#1a73e8;text-decoration:none;">
                        {meeting_link}
                    </a>
                </td>
            </tr>
        """
    else:
        details_html += """
            <tr>
                <td style="padding:8px 0;color:#5f6368;">Meeting Link:</td>
                <td style="padding:8px 0;color:#202124;font-weight:500;">
                    Not set yet — you may receive a separate calendar invite with a video link,
                    or ask HR to enable Google Calendar integration for automatic Meet links.
                </td>
            </tr>
        """

    if safe_notes:
        details_html += f"""
            <tr>
                <td style="padding:8px 0;color:#5f6368;">
                    Notes:
                </td>
                <td style="padding:8px 0;color:#202124;font-weight:500;
                           white-space:pre-line;">
                    {safe_notes}
                </td>
            </tr>
        """

    details_html += """
        </table>
    </div>
    """

    # ------------------------------------------------------------------
    # Message body: one extra line "Your interview is updated." then same as invitation
    # ------------------------------------------------------------------
    message = """
    <p style="margin:0 0 16px;font-size:16px;line-height:1.6;color:#2c3e50;font-weight:500;">
        Your interview is updated.
    </p>
    """ + details_html + """
    <p style="margin:24px 0 0;font-size:16px;line-height:1.6;color:#2c3e50;">
        Please confirm your availability by clicking one of the buttons below.
        We look forward to speaking with you.
    </p>
    """

    # ------------------------------------------------------------------
    # Action buttons (same as invitation)
    # ------------------------------------------------------------------
    buttons_html = ""
    if accept_url:
        buttons_html += (
            f'<a href="{accept_url}" '
            f'style="display:inline-block;background:#34a853;color:#fff;'
            f'padding:14px 32px;border-radius:4px;margin-right:12px;'
            f'text-decoration:none;font-weight:500;">Accept Invitation</a>'
        )

    if decline_url:
        buttons_html += (
            f'<a href="{decline_url}" '
            f'style="display:inline-block;background:#ea4335;color:#fff;'
            f'padding:14px 32px;border-radius:4px;'
            f'text-decoration:none;font-weight:500;">Decline Invitation</a>'
        )

    if not buttons_html:
        buttons_html = (
            '<p style="color:#5f6368;font-size:14px;">'
            'Please contact HR to confirm your availability.'
            '</p>'
        )

    # ------------------------------------------------------------------
    # Final HTML
    # ------------------------------------------------------------------
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>{interview_type_label} Interview Updated - {job_title}</title>
    </head>
    <body style="background:#f5f5f5;font-family:Arial,sans-serif;">
        <table width="100%" cellpadding="0" cellspacing="0">
            <tr>
                <td align="center" style="padding:24px;">
                    <table width="600" style="background:#fff;border-radius:8px;">
                        <tr>
                            <td style="background:#1a73e8;padding:32px;text-align:center;">
                                <h1 style="color:#fff;margin:0;">
                                    {interview_type_label} Interview Updated
                                </h1>
                            </td>
                        </tr>
                        <tr>
                            <td style="padding:40px;">
                                {message}
                                <div style="text-align:center;margin:32px 0;">
                                    {buttons_html}
                                </div>
                            </td>
                        </tr>
                        <tr>
                            <td style="background:#f8f9fa;padding:20px;text-align:center;
                                       font-size:12px;color:#5f6368;">
                                © 2026 MUST Company. All rights reserved.
                            </td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """

    subject = f"{interview_type_label} Interview Updated - {job_title}"
    await send_email(application_email, subject, html_content)
