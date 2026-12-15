
import argparse
import json
import os
import shutil
import tempfile

from pathlib import Path

from app.knowledge.document import KnowledgeDocument

from app.knowledge.repository import DEFAULT_KNOWLEDGE_PATH


def migrate_knowledge_base(
    file_path: Path,
    apply: bool = False
):

    file_path = Path(file_path)

    with file_path.open(
        "r",
        encoding="utf-8-sig"
    ) as file:

        raw_documents = json.load(file)

    if not isinstance(raw_documents, list):

        raise ValueError(
            "Expected a JSON array of articles."
        )

    migrated_documents = []

    article_ids = set()

    for index, raw_document in enumerate(raw_documents):

        if not isinstance(raw_document, dict):

            raise ValueError(
                f"Invalid article at index {index}."
            )

        document_data = dict(raw_document)

        # Preserve existing metadata.

        document_data.setdefault(
            "status",
            "published"
        )

        document_data.setdefault(
            "version",
            1
        )

        document_data.setdefault(
            "source",
            "data/knowledge_base.json"
        )

        document_data.setdefault(
            "owner",
            None
        )

        document_data.setdefault(
            "keywords",
            []
        )

        document_data.setdefault(
            "tags",
            []
        )

        document_data.setdefault(
            "created_at",
            None
        )

        document_data.setdefault(
            "updated_at",
            None
        )

        # Validate before modifying any file.

        document = KnowledgeDocument.model_validate(
            document_data
        )

        if document.article_id in article_ids:

            raise ValueError(
                f"Duplicate article ID: "
                f"{document.article_id}"
            )

        article_ids.add(document.article_id)

        migrated_documents.append(
            document.model_dump(mode="json")
        )

        print(
            f"Validated: {document.article_id} "
            f"| {document.title} "
            f"| Version: {document.version} "
            f"| Status: {document.status.value}"
        )

    print(
        f"\nTotal validated documents: "
        f"{len(migrated_documents)}"
    )

    # Dry-run mode is the default.

    if not apply:

        print(
            "Dry run completed. "
            "No files were modified."
        )

        return

    if raw_documents == migrated_documents:

        print("Knowledge base is already migrated.")

        return

    backup_path = file_path.with_suffix(
        ".pre_phase52.json.bak"
    )

    if backup_path.exists():

        raise FileExistsError(
            f"Backup already exists: {backup_path}. "
            "Review it before applying another migration."
        )

    shutil.copy2(
        file_path,
        backup_path
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=file_path.parent,
            delete=False
        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

            json.dump(
                migrated_documents,
                temporary_file,
                indent=4,
                ensure_ascii=False
            )

            temporary_file.write("\n")

        # Replace only after complete validation
        # and successful temporary file creation.

        os.replace(
            temporary_path,
            file_path
        )

    finally:

        if (
            temporary_path is not None
            and temporary_path.exists()
        ):

            temporary_path.unlink()

    print(f"Backup created: {backup_path}")

    print("Knowledge base migration completed.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_KNOWLEDGE_PATH
    )

    args = parser.parse_args()

    migrate_knowledge_base(
        file_path=args.file,
        apply=args.apply
    )