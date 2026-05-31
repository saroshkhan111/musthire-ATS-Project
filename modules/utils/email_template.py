from core.config import settings
def generate_email_template(
    title: str,
    subtitle: str,
    message: str,
    button_text: str,
    link: str,
    logo_text: str = "Must Hire",
    security_note: str = None,
    footer_note: str = f"If you have any questions, contact us at {settings.EMAIL_USER or 'info@must.company'}",
):
    return f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f8f9fa;
        }}
        .container {{
            background: white;
            border-radius: 12px;
            padding: 40px;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
            border: 1px solid #e9ecef;
        }}
        .header {{
            text-align: center;
            margin-bottom: 30px;
        }}
        .logo {{
            width: 100px;
            height: 100px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 50%;
            margin: 0 auto 20px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 24px;
            color: white;
            font-weight: bold;
        }}
        h1 {{
            color: #2c3e50;
            margin: 0 0 10px 0;
            font-size: 28px;
            font-weight: 600;
        }}
        .subtitle {{
            color: #6c757d;
            font-size: 16px;
            margin: 0 0 30px 0;
        }}
        .content {{
            text-align: center;
            margin-bottom: 40px;
        }}
        .message {{
            font-size: 16px;
            color: #495057;
            margin-bottom: 30px;
            line-height: 1.8;
        }}
        .action-button {{
            display: inline-block;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            text-decoration: none;
            padding: 16px 32px;
            border-radius: 8px;
            font-weight: 600;
            font-size: 16px;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(102, 126, 234, 0.4);
        }}
        .action-button:hover {{
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(102, 126, 234, 0.6);
        }}
        .footer {{
            margin-top: 40px;
            padding-top: 30px;
            border-top: 1px solid #e9ecef;
            text-align: center;
        }}
        .footer p {{
            color: #6c757d;
            font-size: 14px;
            margin: 5px 0;
        }}
        .security-note {{
            background: #f8f9fa;
            border-left: 4px solid #17a2b8;
            padding: 15px;
            margin: 30px 0;
            border-radius: 4px;
        }}
        .security-note p {{
            margin: 0;
            color: #495057;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="logo">{logo_text}</div>
            <h1>{title}</h1>
            <p class="subtitle">{subtitle}</p>
        </div>

        <div class="content">
            <p class="message">{message}</p>
            <a href="{link}" class="action-button">{button_text}</a>
        </div>

        {"<div class='security-note'><p><strong>Security Notice:</strong> " + security_note + "</p></div>" if security_note else ""}

        <div class="footer">
            <p>If the button doesn't work, copy and paste this link into your browser:</p>
            <p style="word-break: break-all; color: #667eea;">{link}</p>
            <p style="margin-top: 20px;">© 2026 MUST Company. All rights reserved.</p>
            <p>{footer_note}</p>
        </div>
    </div>
</body>
</html>
"""
