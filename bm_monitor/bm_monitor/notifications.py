import logging
import smtplib
from email.message import EmailMessage
import requests
from typing import List, Optional

logger = logging.getLogger(__name__)

class NotificationManager:
    def __init__(self, config):
        self.config = config

    def _send_smtp_email(self, subject: str, body: str):
        if not self.config.smtp_host or not self.config.smtp_from or not self.config.alert_to:
            return
            
        try:
            msg = EmailMessage()
            msg.set_content(body)
            msg['Subject'] = subject
            msg['From'] = self.config.smtp_from
            msg['To'] = ", ".join(self.config.alert_to)

            logger.debug(f"Sending SMTP email to {self.config.alert_to}")
            server = smtplib.SMTP(self.config.smtp_host, self.config.smtp_port)
            server.ehlo()
            server.starttls()
            server.ehlo()
            if self.config.smtp_user and self.config.smtp_pass:
                server.login(self.config.smtp_user, self.config.smtp_pass)
            server.send_message(msg)
            server.quit()
            logger.info(f"Email sent successfully to {len(self.config.alert_to)} recipients")
        except Exception as e:
            logger.error(f"Failed to send SMTP email: {e}")

    def _send_slack_webhook(self, subject: str, body: str):
        if not self.config.slack_webhook_url:
            return
            
        try:
            logger.debug("Sending message to Slack webhook")
            payload = {
                "text": f"*{subject}*\n{body}"
            }
            resp = requests.post(self.config.slack_webhook_url, json=payload, timeout=5)
            resp.raise_for_status()
            logger.info("Slack notification sent successfully")
        except Exception as e:
            logger.error(f"Failed to send Slack webhook: {e}")

    def send_notification(self, subject: str, body: str):
        self._send_smtp_email(subject, body)
        self._send_slack_webhook(subject, body)
