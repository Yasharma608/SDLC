import subprocess
from pathlib import Path

from langchain_core.tools import tool
from loguru import logger

from config.settings import settings


def _abs(path: str) -> Path:
    """Resolve path relative to git repo root."""
    p = Path(path)
    if not p.is_absolute():
        p = Path(settings.git_repo_path) / p
    return p


@tool
def read_file(path: str) -> str:
    """Read and return the contents of a file. Path can be relative to the repo root."""
    try:
        content = _abs(path).read_text(encoding="utf-8")
        logger.debug(f"Read file: {path} ({len(content)} chars)")
        return content
    except FileNotFoundError:
        logger.warning(f"read_file: file not found: {path}")
        return ""
    except Exception as e:
        logger.error(f"read_file failed for '{path}': {e}")
        raise


@tool
def write_file(path: str, content: str) -> dict:
    """Write content to a file, creating parent directories as needed."""
    try:
        target = _abs(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        logger.info(f"Wrote file: {path} ({len(content)} chars)")
        return {"path": path, "bytes": len(content.encode())}
    except Exception as e:
        logger.error(f"write_file failed for '{path}': {e}")
        raise


@tool
def list_directory(path: str = "") -> list[str]:
    """List all files recursively under a directory. Path is relative to repo root."""
    try:
        target = _abs(path) if path else Path(settings.git_repo_path)
        files = [
            str(f.relative_to(settings.git_repo_path))
            for f in target.rglob("*")
            if f.is_file() and ".git" not in f.parts
        ]
        logger.debug(f"Listed {len(files)} files under '{path or '/'}'")
        return sorted(files)
    except Exception as e:
        logger.error(f"list_directory failed for '{path}': {e}")
        raise


@tool
def file_exists(path: str) -> bool:
    """Check whether a file exists at the given path (relative to repo root)."""
    return _abs(path).is_file()


@tool
def run_command(command: str) -> dict:
    """Run a shell command inside the git repo directory and return stdout/stderr/exit code."""
    try:
        logger.info(f"Running command: {command}")
        result = subprocess.run(
            command,
            shell=True,
            cwd=settings.git_repo_path,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except subprocess.TimeoutExpired:
        logger.error(f"Command timed out: {command}")
        raise
    except Exception as e:
        logger.error(f"run_command failed: {e}")
        raise
