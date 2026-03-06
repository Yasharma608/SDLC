import pytest
from unittest.mock import MagicMock, patch, PropertyMock


def _mock_repo():
    repo = MagicMock()
    repo.active_branch.name = "main"
    return repo


def test_get_current_branch_returns_active_branch():
    from src.tools.git_tool import get_current_branch

    repo = _mock_repo()
    with patch("src.tools.git_tool._repo", return_value=repo):
        result = get_current_branch.invoke({"placeholder": ""})

    assert result == "main"


def test_create_branch_creates_and_checks_out():
    from src.tools.git_tool import create_branch

    repo = _mock_repo()
    new_head = MagicMock()
    repo.create_head.return_value = new_head

    with patch("src.tools.git_tool._repo", return_value=repo):
        result = create_branch.invoke({"branch_name": "PROJ-42-add-login"})

    repo.create_head.assert_called_once()
    new_head.checkout.assert_called_once()
    assert "PROJ-42-add-login" in result["branch"]


def test_stage_files_calls_index_add():
    from src.tools.git_tool import stage_files

    repo = _mock_repo()
    files = ["src/auth/login.py", "tests/test_login.py"]

    with patch("src.tools.git_tool._repo", return_value=repo):
        result = stage_files.invoke({"file_paths": files})

    repo.index.add.assert_called_once_with(files)
    assert result["staged"] == files


def test_create_commit_returns_sha():
    from src.tools.git_tool import create_commit

    repo = _mock_repo()
    commit = MagicMock()
    commit.hexsha = "abc123def456abc123def456abc123def456abc1"
    repo.index.commit.return_value = commit

    with patch("src.tools.git_tool._repo", return_value=repo):
        result = create_commit.invoke({"message": "[PROJ-42] Add login endpoint"})

    assert result["sha"] == commit.hexsha
    assert result["message"] == "[PROJ-42] Add login endpoint"
    repo.index.commit.assert_called_once_with("[PROJ-42] Add login endpoint")


def test_push_branch_calls_origin_push():
    from src.tools.git_tool import push_branch

    repo = _mock_repo()
    origin = MagicMock()
    origin.push.return_value = MagicMock()
    repo.remote.return_value = origin

    with patch("src.tools.git_tool._repo", return_value=repo):
        result = push_branch.invoke({"branch_name": "feature/proj-42-add-login"})

    repo.remote.assert_called_once_with("origin")
    origin.push.assert_called_once_with(
        refspec="feature/proj-42-add-login:feature/proj-42-add-login"
    )
    assert result["branch"] == "feature/proj-42-add-login"


def test_stage_files_propagates_exception():
    from src.tools.git_tool import stage_files

    repo = _mock_repo()
    repo.index.add.side_effect = OSError("permission denied")

    with patch("src.tools.git_tool._repo", return_value=repo):
        with pytest.raises(OSError, match="permission denied"):
            stage_files.invoke({"file_paths": ["src/foo.py"]})


def test_list_repo_files_returns_file_paths():
    from src.tools.git_tool import list_repo_files

    blob1 = MagicMock()
    blob1.type = "blob"
    blob1.path = "src/main.py"

    blob2 = MagicMock()
    blob2.type = "blob"
    blob2.path = "tests/test_main.py"

    tree_node = MagicMock()
    tree_node.type = "tree"
    tree_node.path = "src"

    repo = _mock_repo()
    repo.tree.return_value.traverse.return_value = [blob1, blob2, tree_node]

    with patch("src.tools.git_tool._repo", return_value=repo):
        result = list_repo_files.invoke({"subpath": ""})

    assert "src/main.py" in result
    assert "tests/test_main.py" in result
    assert "src" not in result  # tree nodes excluded
