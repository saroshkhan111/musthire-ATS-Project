import aiosmtplib
from email.message import EmailMessage
from modules.utils.email_template import generate_email_template
from core.config import settings


FRONTEND_URL = settings.FRONTEND_URLS[0]

async def send_email(to_email: str, subject: str, html_content: str):
    """Reusable function for sending emails via Gmail SMTP"""
    message = EmailMessage()
    message["From"] = settings.EMAIL_USER
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(html_content, subtype="html")

    await aiosmtplib.send(
        message,
        hostname="smtp.gmail.com",
        port=587,
        start_tls=True,
        username=settings.EMAIL_USER,
        password=settings.EMAIL_PASSWORD,
    )


async def send_verification_email(email: str, token: str):
    """Send email verification link"""
    link = f"{FRONTEND_URL}/verify-email?token={token}"
    html = generate_email_template(
        title="Verify Your Email",
        subtitle="Welcome to Must Hire! Let's get you started.",
        message="Thank you for signing up! Please verify your email address by clicking the button below.",
        button_text="Verify Email",
        link=link,
        security_note="This verification link will expire in 1 hour for your security. If you didn't create an account, please ignore this email."
    )
    await send_email(email, "Verify your Email", html)


async def send_password_reset_email(email: str, token: str):
    """Send password reset link"""
    link = f"{FRONTEND_URL}/reset-password?token={token}"
    html = generate_email_template(
        title="Reset Your Password",
        subtitle="Secure your account with a new password.",
        message="We received a request to reset your password. Click the button below to create a new password.",
        button_text="Reset Password",
        link=link,
        security_note="This password reset link will expire in 1 hour for your security. Only use this link if you requested a password reset."
    )
    await send_email(email, "Reset your password", html)


async def send_hr_invite(email: str, token: str):
    """Send HR invitation email"""
    link = f"{FRONTEND_URL}/signup?token={token}"
    html = generate_email_template(
        title="Your HR Access Awaits — Join MustHire Now",
        subtitle="Welcome to Must Hire! Let's get you started.",
        message="We’re excited to invite you to join MustHire — a modern platform built to help HR professionals like you connect with top talent faster and smarter.",
        button_text="Join Now",
        link=link,
        security_note="This invite link will expire in 1 hour for your security. If you didn’t expect this email, you can safely ignore it."
    )
    await send_email(email, "Your HR Access Awaits — Join MustHire Now", html)
