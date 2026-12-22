from .calendar import (
    CalendarUpdateView,
    CalendarView,
)
from .episodes import (
    MediaEpisodeChangesHistoryView,
    MediaEpisodeConsumptionEntryDetailView,
    MediaEpisodeConsumptionHistoryView,
    MediaEpisodeDetailView,
    MediaEpisodeListDetailView,
    MediaEpisodeListsView,
    MediaEpisodeSyncView,
)
from .library import (
    AvailabilityView,
    EntitlementsView,
    PossessionDetailView,
    PossessionsView,
)
from .lists import (
    ListDetailView,
    ListItemsView,
    ListItemView,
    ListsView,
)
from .media import (
    MediaChangesHistoryView,
    MediaConsumptionEntryDetailView,
    MediaConsumptionHistoryView,
    MediaDetailView,
    MediaListDetailView,
    MediaListsView,
    MediaListView,
    MediaRecommendationsView,
    MediaSeasonsView,
    MediaSyncView,
    MediaTypeChangesHistoryDetailView,
    MediaTypeListView,
)
from .music import (
    ListensListView,
    MusicStatsView,
    MusicTopView,
)
from .platform import (
    ExportView,
    PluginsView,
    SportsEventsView,
)
from .relations import (
    FranchiseDetailView,
    FranchisesView,
    WorkRelationsView,
)
from .search import (
    SearchProviderView,
)
from .seasons import (
    MediaSeasonChangesHistoryView,
    MediaSeasonConsumptionEntryDetailView,
    MediaSeasonConsumptionHistoryView,
    MediaSeasonDetailView,
    MediaSeasonEpisodesView,
    MediaSeasonListDetailView,
    MediaSeasonListsView,
    MediaSeasonSyncView,
)
from .statistics import (
    StatisticsView,
)
from .system import (
    HealthView,
    InfoView,
)
from .works import (
    CatchUpView,
    DiaryView,
    RipQueueView,
    VideosView,
    WantDetailView,
    WantsView,
    WorkDetailView,
    WorkLogView,
    WorkRatingView,
    WorksView,
)

__all__ = [
    "AvailabilityView",
    "CalendarUpdateView",
    "CalendarView",
    "CatchUpView",
    "DiaryView",
    "EntitlementsView",
    "ExportView",
    "FranchiseDetailView",
    "FranchisesView",
    "HealthView",
    "InfoView",
    "ListDetailView",
    "ListItemView",
    "ListItemsView",
    "ListensListView",
    "ListsView",
    "MediaChangesHistoryView",
    "MediaConsumptionEntryDetailView",
    "MediaConsumptionHistoryView",
    "MediaDetailView",
    "MediaEpisodeChangesHistoryView",
    "MediaEpisodeConsumptionEntryDetailView",
    "MediaEpisodeConsumptionHistoryView",
    "MediaEpisodeDetailView",
    "MediaEpisodeListDetailView",
    "MediaEpisodeListsView",
    "MediaEpisodeSyncView",
    "MediaListDetailView",
    "MediaListView",
    "MediaListsView",
    "MediaRecommendationsView",
    "MediaSeasonChangesHistoryView",
    "MediaSeasonConsumptionEntryDetailView",
    "MediaSeasonConsumptionHistoryView",
    "MediaSeasonDetailView",
    "MediaSeasonEpisodesView",
    "MediaSeasonListDetailView",
    "MediaSeasonListsView",
    "MediaSeasonSyncView",
    "MediaSeasonsView",
    "MediaSyncView",
    "MediaTypeChangesHistoryDetailView",
    "MediaTypeListView",
    "MusicStatsView",
    "MusicTopView",
    "PluginsView",
    "PossessionDetailView",
    "PossessionsView",
    "RipQueueView",
    "SearchProviderView",
    "SportsEventsView",
    "StatisticsView",
    "VideosView",
    "WantDetailView",
    "WantsView",
    "WorkDetailView",
    "WorkLogView",
    "WorkRatingView",
    "WorkRelationsView",
    "WorksView",
]
