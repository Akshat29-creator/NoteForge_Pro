"""Phase 5 study features: Study Pack, Practice/SM-2, Incremental Merge, Fact-Check, Compare, Q&A, Path & PPTX."""

from backend.study.advanced import (
    StylePreset,
    build_batch_manifest,
    build_learning_path,
    compare_documents,
    cross_doc_qa,
    export_slides_pptx,
)
from backend.study.practice_sm2 import (
    build_targeted_revision_sheet,
    due_cards,
    export_anki_csv,
    grade_quiz_attempt,
    sm2_review,
)
from backend.study.study_pack import generate_study_pack
from backend.study.updater import fact_check_user_notes, merge_new_material

__all__ = [
    "StylePreset",
    "build_batch_manifest",
    "build_learning_path",
    "build_targeted_revision_sheet",
    "compare_documents",
    "cross_doc_qa",
    "due_cards",
    "export_anki_csv",
    "export_slides_pptx",
    "fact_check_user_notes",
    "generate_study_pack",
    "grade_quiz_attempt",
    "merge_new_material",
    "sm2_review",
]
