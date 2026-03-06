from pathlib import Path

import git
from langchain_core.tools import tool
from loguru import logger

from config.settings import settings


def _repo() -> git.Repo:
    return git.Repo(settings.git_repo_path)


@tool
def list_repo_files(subpath: str = "") -> list[str]:
    """List all tracked files in the git repository, optionally under a subpath."""
    try:
        repo = _repo()
        base = Path(settings.git_repo_path)
        target = base / subpath if subpath else base
        files = [
            str(Path(item.path))
            for item in repo.tree().traverse()
            if item.type == "blob" and str(Path(item.path)).startswith(str(subpath))
        ]
        logger.info(f"Listed {len(files)} files under '{subpath or '/'}'")
        return files
    except Exception as e:
        logger.error(f"list_repo_files failed: {e}")
        raise


@tool
def get_current_branch(placeholder: str = "") -> str:
    """Return the name of the currently active git branch."""
    try:
        repo = _repo()
        return repo.active_branch.name
    except Exception as e:
        logger.error(f"get_current_branch failed: {e}")
        raise


@tool
def create_branch(branch_name: str) -> dict:
    """Create and checkout a new git branch. Uses settings.git_branch_prefix as prefix."""
    try:
        repo = _repo()
        full_name = f"{settings.git_branch_prefix}{branch_name}"
        new_branch = repo.create_head(full_name)
        new_branch.checkout()
        logger.info(f"Created and checked out branch '{full_name}'")
        return {"branch": full_name}
    except Exception as e:
        logger.error(f"create_branch failed: {e}")
        raise


@tool
def stage_files(file_paths: list[str]) -> dict:
    """Stage a list of file paths for the next git commit."""
    try:
        repo = _repo()
        repo.index.add(file_paths)
        logger.info(f"Staged {len(file_paths)} files: {file_paths}")
        return {"staged": file_paths}
    except Exception as e:
        logger.error(f"stage_files failed: {e}")
        raise


@tool
def create_commit(message: str) -> dict:
    """Create a git commit with the given message. Files must be staged first."""
    try:
        repo = _repo()
        commit = repo.index.commit(message)
        logger.info(f"Created commit {commit.hexsha[:8]}: {message[:60]}")
        return {"sha": commit.hexsha, "message": message}
    except Exception as e:
        logger.error(f"create_commit failed: {e}")
        raise


@tool
def push_branch(branch_name: str) -> dict:
    """Push the given branch to the 'origin' remote."""
    try:
        repo = _repo()
        origin = repo.remote("origin")
        push_info = origin.push(refspec=f"{branch_name}:{branch_name}")
        logger.info(f"Pushed branch '{branch_name}' to origin")
        return {"branch": branch_name, "push_info": str(push_info)}
    except Exception as e:
        logger.error(f"push_branch failed for '{branch_name}': {e}")
        raise
