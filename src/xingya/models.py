from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class BookSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(default="小芽", min_length=1, max_length=20)
    age: int = Field(default=6, ge=3, le=12)
    interest: str = Field(default="观察小动物", min_length=1, max_length=100)
    theme: str = "森林冒险"
    moral: str = Field(default="学会合作与分享", min_length=1, max_length=120)
    style: str = Field(default="温柔水彩", min_length=1, max_length=50)
    page_count: Literal[4, 6] = 6

    @field_validator("theme")
    @classmethod
    def check_theme(cls, value):
        aliases = {"forest": "森林冒险", "space": "星际旅行", "ocean": "海洋探索"}
        value = aliases.get(value, value)
        if value not in {"森林冒险", "星际旅行", "海洋探索"}:
            raise ValueError("请选择森林冒险、星际旅行或海洋探索")
        return value


class PageEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)


class RegenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["text", "image", "audio"] = "text"
    instruction: str = Field(default="让内容更加生动，保留原来的情节和角色", max_length=500)


class GeneratedPage(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)
    visual_prompt: str = Field(min_length=1, max_length=3000)


class Character(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    appearance: str = Field(min_length=1, max_length=500)


class GeneratedStory(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    subtitle: str = Field(default="", max_length=160)
    characters: list[Character] = Field(min_length=1, max_length=6)
    pages: list[GeneratedPage] = Field(min_length=4, max_length=6)
