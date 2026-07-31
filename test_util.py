"""
Tests for pNote utilities
"""

import tempfile
from pathlib import Path

import pytest

from util import (
    _detect_format,
    _transform_to_notebook_lite_url,
    _validate_notebook_lite_url,
    combine_files_to_json,
    decrypt_to_files,
)


class TestFormatDetection:
    def test_detect_format_python(self):
        assert _detect_format("script.py") == "syntaxhighlighting"
        assert _detect_format("file.pyw") == "syntaxhighlighting"

    def test_detect_format_javascript(self):
        assert _detect_format("app.js") == "syntaxhighlighting"
        assert _detect_format("component.tsx") == "syntaxhighlighting"

    def test_detect_format_markdown(self):
        assert _detect_format("README.md") == "markdown"
        assert _detect_format("doc.markdown") == "markdown"

    def test_detect_format_unknown(self):
        assert _detect_format("data.txt") == "plaintext"
        assert _detect_format("file.unknown") == "plaintext"


class TestURLTransformation:
    def test_transform_privatebin_to_notebook_lite(self):
        privatebin_url = "https://paste.i2pd.xyz/?a4f313580c148670#F21RSQNzWKceDmTq4CopMEN8FviZzxLNynUSHamEMn2v"
        decryption_key = "F21RSQNzWKceDmTq4CopMEN8FviZzxLNynUSHamEMn2v"
        result = _transform_to_notebook_lite_url(privatebin_url, decryption_key)
        expected = "https://privapps.github.io/Notebook-lite/index.html#F21RSQNzWKceDmTq4CopMEN8FviZzxLNynUSHamEMn2v@https://paste.i2pd.xyz/?a4f313580c148670"
        assert result == expected

    def test_transform_with_different_server(self):
        privatebin_url = "https://paste.eccologic.net/?xyz123#ABC789"
        decryption_key = "ABC789"
        result = _transform_to_notebook_lite_url(privatebin_url, decryption_key)
        assert result.startswith("https://privapps.github.io/Notebook-lite/index.html#ABC789@")
        assert "https://paste.eccologic.net/?xyz123" in result

    def test_transform_includes_decryption_key_and_separator(self):
        privatebin_url = "https://paste.example.com/?123#key456"
        decryption_key = "key456"
        result = _transform_to_notebook_lite_url(privatebin_url, decryption_key)
        assert "#key456@https://" in result
        assert "paste.example.com/?123" in result


class TestURLValidation:
    def test_validate_correct_format(self):
        valid_url = "https://privapps.github.io/Notebook-lite/index.html#KEY@https://paste.i2pd.xyz/?id123"
        assert _validate_notebook_lite_url(valid_url) is True

    def test_validate_missing_https_in_fragment(self):
        invalid_url = "https://privapps.github.io/Notebook-lite/index.html#KEY@paste.i2pd.xyz/?id123"
        assert _validate_notebook_lite_url(invalid_url) is False

    def test_validate_empty_url(self):
        assert _validate_notebook_lite_url("") is False

    def test_validate_none_url(self):
        assert _validate_notebook_lite_url(None) is False

    def test_transform_output_always_valid(self):
        privatebin_url = "https://paste.i2pd.xyz/?abc123#KEY789"
        decryption_key = "KEY789"
        result = _transform_to_notebook_lite_url(privatebin_url, decryption_key)
        assert _validate_notebook_lite_url(result) is True


class TestFileCombination:
    def test_combine_single_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.txt"
            test_file.write_text("Test content")
            result = combine_files_to_json([str(test_file)])
            assert isinstance(result, list)
            assert len(result) == 2
            assert isinstance(result[0], list)
            assert len(result[0]) == 1
            assert result[0][0]["name"] == "test"
            assert result[0][0]["content"] == "Test content"
            assert "date" in result[0][0]

    def test_combine_multiple_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            file1 = Path(tmpdir) / "file1.md"
            file1.write_text("Content 1")
            file2 = Path(tmpdir) / "file2.md"
            file2.write_text("Content 2")
            file3 = Path(tmpdir) / "file3.md"
            file3.write_text("Content 3")
            result = combine_files_to_json([str(file1), str(file2), str(file3)])
            assert len(result) == 2
            assert len(result[0]) == 3
            assert result[0][0]["name"] == "file1"
            assert result[0][1]["name"] == "file2"
            assert result[0][2]["name"] == "file3"

    def test_combine_with_metadata(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            file1 = Path(tmpdir) / "file1.txt"
            file1.write_text("Content")
            result = combine_files_to_json([str(file1)])
            assert len(result) == 2
            metadata = result[1]
            assert metadata["name"] == ""
            assert metadata["description"] == ""

    def test_combine_with_title_and_description(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            file1 = Path(tmpdir) / "file1.txt"
            file1.write_text("Content")
            result = combine_files_to_json([str(file1)], title="My Title", description="My Desc")
            assert len(result) == 2
            metadata = result[1]
            assert metadata["name"] == "My Title"
            assert metadata["description"] == "My Desc"

    def test_combine_with_custom_names(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            file1 = Path(tmpdir) / "a.txt"
            file1.write_text("Content 1")
            file2 = Path(tmpdir) / "b.txt"
            file2.write_text("Content 2")
            result = combine_files_to_json([str(file1), str(file2)], names=["Secret", "Config"])
            assert result[0][0]["name"] == "Secret"
            assert result[0][1]["name"] == "Config"

    def test_combine_with_partial_names(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            file1 = Path(tmpdir) / "a.txt"
            file1.write_text("Content 1")
            file2 = Path(tmpdir) / "b.txt"
            file2.write_text("Content 2")
            result = combine_files_to_json([str(file1), str(file2)], names=["Secret"])
            assert result[0][0]["name"] == "Secret"
            assert result[0][1]["name"] == "b"

    def test_combine_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            combine_files_to_json(["/nonexistent/file.txt"])

    def test_combine_empty_list(self):
        result = combine_files_to_json([])
        assert result == []

    def test_combine_preserves_content(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.md"
            original_content = "# Title\n\nSome content\nWith multiple lines\n"
            test_file.write_text(original_content)
            result = combine_files_to_json([str(test_file)])
            assert result[0][0]["content"] == original_content

    def test_combine_process_substitution(self):
        import os
        read_fd, write_fd = os.pipe()
        os.write(write_fd, b"hello from fd")
        os.close(write_fd)
        fd_path = f"/dev/fd/{read_fd}"
        try:
            result = combine_files_to_json([fd_path])
            assert len(result) == 2
            assert result[0][0]["content"] == "hello from fd"
            assert result[0][0]["name"] == str(read_fd)
        finally:
            os.close(read_fd)

    def test_combine_name_underscore_to_space(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "my_file_name.md"
            test_file.write_text("Content")
            result = combine_files_to_json([str(test_file)])
            assert result[0][0]["name"] == "my file name"

    def test_combine_name_trim_whitespace(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "  spaces  .md"
            test_file.write_text("Content")
            result = combine_files_to_json([str(test_file)])
            assert result[0][0]["name"] == "spaces"

    def test_combine_name_underscore_and_trim(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "  my_file_name  .md"
            test_file.write_text("Content")
            result = combine_files_to_json([str(test_file)])
            assert result[0][0]["name"] == "my file name"

    def test_combine_custom_name_underscore_to_space(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.md"
            test_file.write_text("Content")
            result = combine_files_to_json([str(test_file)], names=["my_custom_name"])
            assert result[0][0]["name"] == "my custom name"


class TestDecryptToFiles:
    def test_unwrap_code_block(self):
        parsed = [
            [
                {"name": "script", "content": "```py\nprint('hello')\n```", "date": "2025-01-01T00:00:00Z"},
            ],
            {"name": "My Project", "description": ""},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            assert len(written) == 1
            assert written[0].endswith("01_script.py")
            assert "print('hello')" in Path(written[0]).read_text()
            assert Path(written[0]).read_text() == "print('hello')"
            assert "My Project" in written[0]
            assert "```" not in Path(written[0]).read_text()

    def test_md_files_not_unwrapped(self):
        parsed = [
            [
                {"name": "readme", "content": "# Title\n\nBody", "date": "2025-01-01T00:00:00Z"},
            ],
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            assert written[0].endswith("01_readme.md")
            content = Path(written[0]).read_text()
            assert content == "# Title\n\nBody"

    def test_date_not_in_file(self):
        parsed = [
            [
                {"name": "notes", "content": "Hello", "date": "2025-01-01T00:00:00Z"},
            ],
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            content = Path(written[0]).read_text()
            assert "2025-01-01" not in content

    def test_no_title_creates_files_directly(self):
        parsed = [
            [
                {"name": "doc", "content": "Body", "date": "2025-01-01T00:00:00Z"},
            ],
            {"name": "", "description": ""},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            assert len(written) == 1
            assert written[0].endswith("01_doc.md")
            assert Path(written[0]).parent == Path(tmpdir)

    def test_duplicate_names_get_index(self):
        parsed = [
            [
                {"name": "same", "content": "A", "date": ""},
                {"name": "same", "content": "B", "date": ""},
                {"name": "same", "content": "C", "date": ""},
            ],
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            assert len(written) == 3
            names = [Path(p).name for p in written]
            assert names[0] == "01_same.md"
            assert names[1] == "02_same-1.md"
            assert names[2] == "03_same-2.md"
            assert Path(written[0]).read_text() == "A"
            assert Path(written[1]).read_text() == "B"
            assert Path(written[2]).read_text() == "C"

    def test_wrapped_and_md_mixed(self):
        parsed = [
            [
                {"name": "readme", "content": "# Hi", "date": ""},
                {"name": "run", "content": "```sh\necho hi\n```", "date": ""},
                {"name": "data", "content": "raw text", "date": ""},
            ],
            {"name": "Test", "description": ""},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            assert len(written) == 3
            exts = [Path(p).suffix for p in written]
            assert exts[0] == ".md"
            assert exts[1] == ".sh"
            assert exts[2] == ".md"
            assert Path(written[1]).read_text() == "echo hi"

    def test_prefixes_preserve_record_order(self):
        parsed = [[
            {"name": "z-last", "content": "z", "date": ""},
            {"name": "a-first", "content": "a", "date": ""},
            {"name": "middle", "content": "m", "date": ""},
        ]]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            names = [Path(path).name for path in written]
            assert names == ["01_z-last.md", "02_a-first.md", "03_middle.md"]
            assert sorted(names) == names

    def test_prefix_widens_for_more_than_99_records(self):
        records = [
            {"name": f"file-{index}", "content": str(index), "date": ""}
            for index in range(100)
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files([records], tmpdir)
            names = [Path(path).name for path in written]
            assert names[0] == "001_file-0.md"
            assert names[-1] == "100_file-99.md"
            assert sorted(names) == names

    def test_empty_input(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files([], tmpdir)
            assert written == []

    def test_spaces_underscore_reversal(self):
        parsed = [
            [
                {"name": "my file name", "content": "x", "date": ""},
            ],
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            assert Path(written[0]).name == "01_my_file_name.md"

    def test_path_separators_are_flattened(self):
        parsed = [
            [
                {"name": "ODS Table/Query", "content": "```sql\nselect 1\n```", "date": ""},
                {"name": r"Windows\Path", "content": "text", "date": ""},
            ],
            {"name": "Project/Notes", "description": ""},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            written = decrypt_to_files(parsed, tmpdir)
            names = [Path(path).name for path in written]
            output_dir = Path(tmpdir) / "Project_Notes"

            assert names == ["01_ODS_Table_Query.sql", "02_Windows_Path.md"]
            assert all(Path(path).parent == output_dir for path in written)
            assert output_dir.is_dir()
