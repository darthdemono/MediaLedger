"""The simple preferences: what the settings form may save, and what is valid.

Add a checkbox or a select here, not in the view.
"""

from users.models import (
    DateFormatChoices,
    QuickWatchDateChoices,
    TimeFormatChoices,
    TimeUnitChoices,
    WeekStartDayChoices,
)

FLAGS = (
    "clickable_media_cards",
    "obfuscate_unseen_episodes",
    "progress_bar",
    "hide_completed_recommendations",
    "hide_zero_rating",
    "show_adult_titles",
)

CHOICES = {
    "quick_watch_date": QuickWatchDateChoices,
    "date_format": DateFormatChoices,
    "time_format": TimeFormatChoices,
    "week_start_day": WeekStartDayChoices,
    "time_unit": TimeUnitChoices,
}


def apply(user, post):
    """Copy a submitted settings form onto a user, ignoring unknown values."""
    for name in FLAGS:
        setattr(user, name, name in post)
    for name, choices in CHOICES.items():
        value = post.get(name)
        if value in choices.values:
            setattr(user, name, value)
