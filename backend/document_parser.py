"""
文档解析模块

支持格式：
- .txt：直接读取文本
- .docx：使用 python-docx 提取
- .pdf：使用 PyPDF2 提取
"""

from pathlib import Path
from typing import Union

from utils import logger


class DocumentParser:
    """文档解析器，统一接口提取文本"""

    @staticmethod
    def extract_text(file_path: Union[str, Path]) -> str:
        """
        从文档中提取文字内容
        :param file_path: 文档路径
        :return: 提取的文字内容
        :raises ValueError: 不支持的文件格式
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        suffix = path.suffix.lower()

        if suffix == ".txt":
            return DocumentParser._read_txt(path)
        elif suffix == ".docx":
            return DocumentParser._read_docx(path)
        elif suffix == ".pdf":
            return DocumentParser._read_pdf(path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .txt / .docx / .pdf")

    @staticmethod
    def _read_txt(path: Path) -> str:
        """读取纯文本文件"""
        logger.info(f"[Parser] 读取 TXT: {path}")
        try:
            # 尝试 UTF-8，失败则用系统编码
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            # 回退到系统编码
            import locale
            encoding = locale.getpreferredencoding()
            with open(path, "r", encoding=encoding) as f:
                return f.read()

    @staticmethod
    def _read_docx(path: Path) -> str:
        """读取 Word 文档"""
        logger.info(f"[Parser] 读取 DOCX: {path}")
        try:
            import docx
        except ImportError:
            raise ImportError("请安装 python-docx: pip install python-docx")

        doc = docx.Document(str(path))
        paragraphs = [p.text for p in doc.paragraphs]
        text = "\n".join(paragraphs)

        # 也读取表格中的文字
        for table in doc.tables:
            for row in table.rows:
                row_texts = [cell.text for cell in row.cells]
                text += "\n" + "\t".join(row_texts)

        return text.strip()

    @staticmethod
    def _read_pdf(path: Path) -> str:
        """读取 PDF 文档"""
        logger.info(f"[Parser] 读取 PDF: {path}")
        try:
            import PyPDF2
        except ImportError:
            raise ImportError("请安装 PyPDF2: pip install PyPDF2")

        text_parts = []
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page_num, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text.strip():
                    text_parts.append(page_text)

        return "\n".join(text_parts)

    @staticmethod
    def supported_formats() -> list:
        """返回支持的格式列表"""
        return [".txt", ".docx", ".pdf"]

    @staticmethod
    def format_description() -> str:
        """返回格式说明"""
        return "支持 .txt、.docx（Word）、.pdf 格式"
