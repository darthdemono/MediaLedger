from django.conf import settings
from django.urls import re_path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)

from . import views

urlpatterns = [
    re_path(r"^calendar/?$", views.CalendarView.as_view(), name="api_calendar"),
    re_path(
        r"^calendar/update/?$",
        views.CalendarUpdateView.as_view(),
        name="api_update_calendar",
    ),
    re_path(
        r"^changes_history/(?P<media_type>[^/]+)/(?P<history_id>[^/]+)/?$",
        views.MediaTypeChangesHistoryDetailView.as_view(),
        name="api_media_changes_history_detail",
    ),
    re_path(r"^franchises/?$", views.FranchisesView.as_view(), name="api_franchises"),
    re_path(
        r"^franchises/(?P<franchise_id>\d+)/?$",
        views.FranchiseDetailView.as_view(),
        name="api_franchise_detail",
    ),
    re_path(r"^health/?$", views.HealthView.as_view(), name="api_health"),
    re_path(r"^info/?$", views.InfoView.as_view(), name="api_info"),
    re_path(
        r"^library/availability/?$",
        views.AvailabilityView.as_view(),
        name="api_library_availability",
    ),
    re_path(
        r"^library/entitlements/?$",
        views.EntitlementsView.as_view(),
        name="api_library_entitlements",
    ),
    re_path(
        r"^library/possessions/?$",
        views.PossessionsView.as_view(),
        name="api_library_possessions",
    ),
    re_path(r"^listens/?$", views.ListensListView.as_view(), name="api_listens"),
    re_path(r"^lists/?$", views.ListsView.as_view(), name="api_lists"),
    re_path(
        r"^lists/(?P<list_id>\d+)/?$",
        views.ListDetailView.as_view(),
        name="api_list_detail",
    ),
    re_path(
        r"^lists/(?P<list_id>\d+)/items/?$",
        views.ListItemsView.as_view(),
        name="api_list_items",
    ),
    re_path(
        r"^lists/(?P<list_id>\d+)/items/(?P<list_item_id>\d+)/?$",
        views.ListItemView.as_view(),
        name="api_list_item_detail",
    ),
    re_path(r"^media/?$", views.MediaListView.as_view(), name="api_media_list"),
    re_path(
        r"^media/(?P<media_type>[^/]+)/?$",
        views.MediaTypeListView.as_view(),
        name="api_media_type_list",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/?$",
        views.MediaDetailView.as_view(),
        name="api_media_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/changes_history/?$",
        views.MediaChangesHistoryView.as_view(),
        name="api_media_changes_history",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/history/?$",
        views.MediaConsumptionHistoryView.as_view(),
        name="api_media_consumption_history",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/history/(?P<consumption_id>\d+)/?$",
        views.MediaConsumptionEntryDetailView.as_view(),
        name="api_media_consumption_entry_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/lists/?$",
        views.MediaListsView.as_view(),
        name="api_media_lists",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/lists/(?P<list_id>\d+)/?$",
        views.MediaListDetailView.as_view(),
        name="api_media_list_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/recommendations/?$",
        views.MediaRecommendationsView.as_view(),
        name="api_media_recommendations",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/seasons/?$",
        views.MediaSeasonsView.as_view(),
        name="api_media_seasons",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/sync/?$",
        views.MediaSyncView.as_view(),
        name="api_media_sync",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/?$",
        views.MediaSeasonDetailView.as_view(),
        name="api_media_season_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/changes_history/?$",
        views.MediaSeasonChangesHistoryView.as_view(),
        name="api_media_season_changes_history",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/episodes/?$",
        views.MediaSeasonEpisodesView.as_view(),
        name="api_media_season_episodes",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/history/?$",
        views.MediaSeasonConsumptionHistoryView.as_view(),
        name="api_media_season_consumption_history",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/history/(?P<consumption_id>\d+)/?$",
        views.MediaSeasonConsumptionEntryDetailView.as_view(),
        name="api_media_season_consumption_entry_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/lists/?$",
        views.MediaSeasonListsView.as_view(),
        name="api_media_season_lists",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/lists/(?P<list_id>\d+)/?$",
        views.MediaSeasonListDetailView.as_view(),
        name="api_media_season_list_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/sync/?$",
        views.MediaSeasonSyncView.as_view(),
        name="api_media_season_sync",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/?$",
        views.MediaEpisodeDetailView.as_view(),
        name="api_media_episode_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/changes_history/?$",
        views.MediaEpisodeChangesHistoryView.as_view(),
        name="api_media_episode_changes_history",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/history/?$",
        views.MediaEpisodeConsumptionHistoryView.as_view(),
        name="api_media_episode_consumption_history",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/history/(?P<consumption_id>\d+)/?$",
        views.MediaEpisodeConsumptionEntryDetailView.as_view(),
        name="api_media_episode_consumption_entry_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/lists/?$",
        views.MediaEpisodeListsView.as_view(),
        name="api_media_episode_lists",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/lists/(?P<list_id>\d+)/?$",
        views.MediaEpisodeListDetailView.as_view(),
        name="api_media_episode_list_detail",
    ),
    re_path(
        r"^media/(?P<media_type>[^/]+)/(?P<source>[^/]+)/(?P<media_id>[^/]+)/(?P<season_number>\d+)/(?P<episode_number>\d+)/sync/?$",
        views.MediaEpisodeSyncView.as_view(),
        name="api_media_episode_sync",
    ),
    re_path(r"^music/stats/?$", views.MusicStatsView.as_view(), name="api_music_stats"),
    re_path(
        r"^music/top/(?P<kind>[^/]+)/?$",
        views.MusicTopView.as_view(),
        name="api_music_top",
    ),
    re_path(
        r"^search/(?P<media_type>[^/]+)/?$",
        views.SearchProviderView.as_view(),
        name="api_search_provider",
    ),
    re_path(r"^statistics/?$", views.StatisticsView.as_view(), name="api_statistics"),
    re_path(r"^catch-up/?$", views.CatchUpView.as_view(), name="api_catch_up"),
    re_path(r"^diary/?$", views.DiaryView.as_view(), name="api_diary"),
    re_path(
        r"^exports/(?P<name>[a-z-]+)/?$", views.ExportView.as_view(), name="api_export"
    ),
    re_path(
        r"^library/possessions/(?P<possession_id>\d+)/?$",
        views.PossessionDetailView.as_view(),
        name="api_library_possession",
    ),
    re_path(r"^plugins/?$", views.PluginsView.as_view(), name="api_plugins"),
    re_path(r"^rip-queue/?$", views.RipQueueView.as_view(), name="api_rip_queue"),
    re_path(
        r"^sports/events/?$", views.SportsEventsView.as_view(), name="api_sports_events"
    ),
    re_path(r"^videos/?$", views.VideosView.as_view(), name="api_videos"),
    re_path(r"^wants/?$", views.WantsView.as_view(), name="api_wants"),
    re_path(
        r"^wants/(?P<work_id>\d+)/?$",
        views.WantDetailView.as_view(),
        name="api_want_detail",
    ),
    re_path(r"^works/?$", views.WorksView.as_view(), name="api_works"),
    re_path(
        r"^works/(?P<work_id>\d+)/?$",
        views.WorkDetailView.as_view(),
        name="api_work_detail",
    ),
    re_path(
        r"^works/(?P<work_id>\d+)/log/?$",
        views.WorkLogView.as_view(),
        name="api_work_log",
    ),
    re_path(
        r"^works/(?P<work_id>\d+)/rating/?$",
        views.WorkRatingView.as_view(),
        name="api_work_rating",
    ),
    re_path(
        r"^works/(?P<work_id>\d+)/relations/?$",
        views.WorkRelationsView.as_view(),
        name="api_work_relations",
    ),
]

if settings.SPECTACULAR_ENABLE_SERVE:
    urlpatterns += [
        re_path(r"^schema/?$", SpectacularAPIView.as_view(), name="api_schema"),
        re_path(
            r"^docs/?$",
            SpectacularSwaggerView.as_view(url_name="api_schema"),
            name="api_docs",
        ),
    ]
