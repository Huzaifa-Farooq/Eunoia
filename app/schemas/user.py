import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class UserResponse(BaseModel):
    id: int
    name: str | None
    email: str
    role: str
    email_daily_report: bool = False
    email_weekly_report: bool = False

    model_config = ConfigDict(from_attributes=True)


class UpdateProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


class ReportEmailSettingsRequest(BaseModel):
    """Leave a field out to keep its current value."""

    daily: bool | None = None
    weekly: bool | None = None


class SendTestReportRequest(BaseModel):
    period: str = Field(default="daily", pattern="^(daily|weekly)$")
    # Report for this day (daily) or the Monday-Sunday week containing it (weekly).
    # Left out: yesterday / last week.
    date: dt.date | None = None
    # Set together with `date`: one report covering date..end_date instead (period is then ignored).
    end_date: dt.date | None = None
