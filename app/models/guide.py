"""Content prepared by the current agent for a narrated guide episode."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GuideAsset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    name: str
    card_number: str = ""
    article_card_number: str = ""
    path: str
    source_url: str
    download_url: str = ""
    note: str = ""


class GuideBar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    value: float = Field(ge=0, allow_inf_nan=False)
    color: str = Field(default="#55B9B1", pattern=r"^#[0-9A-Fa-f]{6}$")


class GuideScene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    layout: Literal["cover", "summary", "cards", "table", "bars", "sources"]
    title: str
    subtitle: str = ""
    bullets: list[str] = Field(default_factory=list)
    narration: str = Field(min_length=1)
    asset_ids: list[str] = Field(default_factory=list)
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    bars: list[GuideBar] = Field(default_factory=list)
    unit: str = "CP"
    source_urls: list[str] = Field(default_factory=list)
    note: str = ""
    accent: str = Field(default="#55B9B1", pattern=r"^#[0-9A-Fa-f]{6}$")

    @model_validator(mode="after")
    def content_matches_layout(self):
        if self.layout == "bars" and not self.bars:
            raise ValueError("a bars scene requires bars")
        if self.layout == "table":
            if not self.headers or not self.rows:
                raise ValueError("a table scene requires headers and rows")
            if any(len(row) != len(self.headers) for row in self.rows):
                raise ValueError("table rows must match the header columns")
        return self


class GuideSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_name: str = "zh-CN-XiaoxiaoNeural-Female"
    voice_rate: float = Field(default=1.0, gt=0, allow_inf_nan=False)
    voice_volume: float = Field(default=1.0, ge=0, le=4, allow_inf_nan=False)
    font_name: str = "MicrosoftYaHeiNormal.ttc"
    heading_font_name: str = "MicrosoftYaHeiBold.ttc"
    subtitle_font_size: int = Field(default=42, gt=0)
    bgm_file: str = ""
    bgm_volume: float = Field(default=0.15, ge=0, le=4, allow_inf_nan=False)


class GuideEpisode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    title: str
    date: str
    language: str = "繁體中文"
    source_guide: str
    settings: GuideSettings = Field(default_factory=GuideSettings)
    assets: list[GuideAsset] = Field(default_factory=list)
    scenes: list[GuideScene] = Field(min_length=1)

    @model_validator(mode="after")
    def references_exist(self):
        asset_ids = [asset.asset_id for asset in self.assets]
        scene_ids = [scene.scene_id for scene in self.scenes]
        if len(set(asset_ids)) != len(asset_ids):
            raise ValueError("asset IDs must be unique")
        if len(set(scene_ids)) != len(scene_ids):
            raise ValueError("scene IDs must be unique")
        for scene in self.scenes:
            missing = set(scene.asset_ids) - set(asset_ids)
            if missing:
                raise ValueError(f"{scene.scene_id}: unknown assets: {sorted(missing)}")
        return self

    @classmethod
    def load(cls, path: Path):
        return cls.model_validate_json(path.read_text(encoding="utf-8-sig"))
