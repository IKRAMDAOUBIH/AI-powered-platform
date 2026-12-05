"""Sous-module C.4 & C.5 : ingénierie de prompts structurés et pipeline RAG + LLM."""

from module_C.generation.generator import (
    ProposalGenerator,
    apply_user_edit,
    build_no_evidence_skeleton,
    extract_citations,
    extract_missing_info,
    infer_addressed_requirements,
)
from module_C.generation.llm import (
    FakeLLMClient,
    LLMClient,
    LLMError,
    LLMResponse,
    OpenAICompatibleLLMClient,
    create_llm_client,
)
from module_C.generation.prompts import (
    SECTION_SPECS,
    SECTION_TITLES,
    SectionPromptSpec,
    build_section_prompt,
)

__all__ = [
    "FakeLLMClient",
    "LLMClient",
    "LLMError",
    "LLMResponse",
    "OpenAICompatibleLLMClient",
    "ProposalGenerator",
    "SECTION_SPECS",
    "SECTION_TITLES",
    "SectionPromptSpec",
    "apply_user_edit",
    "build_no_evidence_skeleton",
    "build_section_prompt",
    "create_llm_client",
    "extract_citations",
    "extract_missing_info",
    "infer_addressed_requirements",
]
