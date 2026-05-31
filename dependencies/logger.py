import logging
from datetime import datetime
from typing import Optional
from pathlib import Path




class Logger:
    """
    Thin wrapper around stdlib logging. Console output uses the root handler
    configured by core.logging_config.configure_logging (no duplicate stream handlers).
    """

    def __init__(self, name: str = "MustHire", level: str = "INFO", log_file: Optional[str] = None):
        self.logger = logging.getLogger(name)
        # Inherit level from root when NOTSET
        self.logger.setLevel(logging.NOTSET)
        self.logger.propagate = True

        # Optional file handler only (e.g. local debugging). Disabled on Lambda/serverless if not set.
        if log_file:
            self._ensure_file_handler(log_file, level)

    def _ensure_file_handler(self, log_file: str, level: str) -> None:
        if any(isinstance(h, logging.FileHandler) for h in self.logger.handlers):
            return
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        file_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
        self.logger.addHandler(file_handler)

    def debug(self, message: str, **kwargs):
        self.logger.debug(self._format_message(message, **kwargs))

    def info(self, message: str, **kwargs):
        self.logger.info(self._format_message(message, **kwargs))

    def warning(self, message: str, **kwargs):
        self.logger.warning(self._format_message(message, **kwargs))

    def error(self, message: str, **kwargs):
        exc_info = kwargs.pop("exc_info", False)
        formatted = self._format_message(message, **kwargs)
        self.logger.error(formatted, exc_info=exc_info)

    def critical(self, message: str, **kwargs):
        self.logger.critical(self._format_message(message, **kwargs))

    def _format_message(self, message: str, **kwargs) -> str:
        if kwargs:
            context = " | ".join([f"{k}={v}" for k, v in kwargs.items()])
            return f"{message} | {context}"
        return message

    def log_api_call(self, method: str, endpoint: str, user_id: Optional[str] = None, status_code: Optional[int] = None):
        context = {
            "method": method,
            "endpoint": endpoint,
            "timestamp": datetime.utcnow().isoformat()
        }

        if user_id:
            context["user_id"] = user_id
        if status_code:
            context["status_code"] = status_code

        self.info("API Call", **context)

    def log_database_operation(self, operation: str, table: str, success: bool = True, error: Optional[str] = None):
        context = {
            "operation": operation,
            "table": table,
            "success": success,
            "timestamp": datetime.utcnow().isoformat()
        }

        if error:
            context["error"] = error
            self.error("Database Operation Failed", **context)
        else:
            self.info("Database Operation", **context)

    def log_token_operation(self, operation: str, user_id: Optional[str] = None, token_type: str = "access", success: bool = True):
        context = {
            "operation": operation,
            "token_type": token_type,
            "success": success,
            "timestamp": datetime.utcnow().isoformat()
        }

        if user_id:
            context["user_id"] = user_id

        if success:
            self.info("Token Operation", **context)
        else:
            self.warning("Token Operation Failed", **context)


logger = Logger()
