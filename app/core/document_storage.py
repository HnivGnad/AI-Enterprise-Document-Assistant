import shutil
from pathlib import Path
from typing import BinaryIO
from uuid import UUID


class LocalDocumentStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, document_id: UUID) -> Path:
        return self.root / document_id.hex

    def save(self, document_id: UUID, source: BinaryIO) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.path(document_id)
        destination = path.open("xb")
        try:
            with destination:
                shutil.copyfileobj(source, destination, length=64 * 1024)
        except OSError:
            path.unlink(missing_ok=True)
            raise

    def delete(self, document_id: UUID) -> None:
        self.path(document_id).unlink(missing_ok=True)
