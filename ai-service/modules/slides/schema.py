"""
slide_schema.py
=================

Pydantic request/response models for the slide-navigation / engagement
diagram feature. [EXISTING LIBRARY: Pydantic]
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class SlideEventRequest(BaseModel):
    slide_number: int


class PenRequest(BaseModel):
    page: int = Field(ge=1, le=100000)
    strokes: list[dict] = Field(max_length=300)


class ScreenPenRequest(BaseModel):
    strokes: list[dict] = Field(max_length=300)


class SlideEventOutput(BaseModel):
    slide_number: int
    started_at: str


class SlideEngagementItem(BaseModel):
    slide_number: int
    question_count: int


class SlideEngagementResponse(BaseModel):
    slides: list[SlideEngagementItem]
