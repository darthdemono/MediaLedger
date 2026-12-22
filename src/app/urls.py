from django.urls import path, register_converter

from app import (
    anime_episodes,
    anime_links,
    converters,
    entry_edit,
    game_records,
    public,
    views,
)
from listens import views as listen_views

register_converter(converters.MediaTypeChecker, "media_type")
register_converter(converters.SourceChecker, "source")


urlpatterns = [
    path("", views.home, name="home"),
    path("<str:username>/<media_type:media_type>", views.media_list, name="medialist"),
    path("search", views.media_search, name="search"),
    path("public-os", views.set_public_os, name="set_public_os"),
    path("u/<str:username>/", public.home, name="public_home"),
    path("u/<str:username>/music", listen_views.music, name="public_music"),
    path("u/<str:username>/llms.txt", public.llms_txt, name="public_llms"),
    path("u/<str:username>/journal", public.journal, name="public_journal"),
    path("u/<str:username>/library", public.library, name="public_library"),
    path("game-data/<int:item_id>/", game_records.panel, name="game_panel"),
    path("game-data/<int:item_id>/hide", game_records.hide, name="game_hide"),
    path("anime-episodes/<int:item_id>/", anime_episodes.panel, name="anime_episodes"),
    path(
        "anime-episodes/<int:item_id>/save",
        anime_episodes.save,
        name="anime_episode_save",
    ),
    path("anime-link/<int:item_id>/", anime_links.panel, name="anime_panel"),
    path("anime-link/<int:item_id>/set", anime_links.link, name="anime_link"),
    path("anime-link/<int:item_id>/clear", anime_links.unlink, name="anime_unlink"),
    path(
        "game-data/<int:item_id>/add/<str:kind>",
        game_records.add,
        name="game_record_add",
    ),
    path(
        "game-data/<int:item_id>/import",
        game_records.import_file,
        name="game_record_import",
    ),
    path("game-data/record/<int:pk>/", game_records.record, name="game_record"),
    path(
        "details/<source:source>/<media_type:media_type>/<str:media_id>/<str:title>",
        views.media_details,
        name="media_details",
    ),
    path(
        "details/<source:source>/tv/<str:media_id>/<str:title>/season/<int:season_number>",
        views.season_details,
        name="season_details",
    ),
    path(
        "update-score/<media_type:media_type>/<int:instance_id>",
        views.update_media_score,
        name="update_media_score",
    ),
    # Below update-score/game/<id>, which this pattern would otherwise swallow.
    path("<str:username>/game/<int:item_id>", public.game, name="public_game"),
    path("<str:username>/title/<int:item_id>", public.game, name="public_title"),
    path(
        "details/sync/<source:source>/<media_type:media_type>/<str:media_id>",
        views.sync_metadata,
        name="sync_metadata",
    ),
    path(
        "details/sync/<source:source>/<media_type:media_type>/<str:media_id>/<int:season_number>",
        views.sync_metadata,
        name="sync_metadata",
    ),
    path(
        "track_modal/<source:source>/<media_type:media_type>/<str:media_id>",
        views.track_modal,
        name="track_modal",
    ),
    path(
        "track_modal/<source:source>/<media_type:media_type>/<str:media_id>/<int:season_number>",
        views.track_modal,
        name="track_modal",
    ),
    path(
        "progress_edit/<media_type:media_type>/<int:instance_id>",
        views.progress_edit,
        name="progress_edit",
    ),
    path("media_save", views.media_save, name="media_save"),
    path("media_delete", views.media_delete, name="media_delete"),
    path(
        "user_messages/mark_shown",
        views.mark_user_messages_shown,
        name="mark_user_messages_shown",
    ),
    path("episode_save", views.episode_save, name="episode_save"),
    path(
        "history_modal/<source:source>/<media_type:media_type>/<str:media_id>",
        views.history_modal,
        name="history_modal",
    ),
    path(
        "history_modal/<source:source>/<media_type:media_type>/<str:media_id>/<int:season_number>",
        views.history_modal,
        name="history_modal",
    ),
    path(
        "history_modal/<source:source>/<media_type:media_type>/<str:media_id>/<int:season_number>/<int:episode_number>",
        views.history_modal,
        name="history_modal",
    ),
    path(
        "media/history/<str:media_type>/<int:history_id>/delete/",
        views.delete_history_record,
        name="delete_history_record",
    ),
    path(
        "media/share/<str:media_type>/<int:instance_id>.png",
        views.share_card,
        name="share_card",
    ),
    path(
        "media/notes/<str:media_type>/<int:instance_id>/clear/",
        views.clear_media_notes,
        name="clear_media_notes",
    ),
    path("create", views.create_entry, name="create_entry"),
    path("entry/rename", entry_edit.rename, name="ml_item_rename"),
    path("entry/merge", entry_edit.merge_entry, name="ml_item_merge"),
    path("search/parent_tv", views.search_parent_tv, name="search_parent_tv"),
    path(
        "search/parent_season",
        views.search_parent_season,
        name="search_parent_season",
    ),
    path("statistics", views.statistics, name="statistics"),
    path("journal", views.journal_overview, name="journal_overview"),
    # The old timeline of edits and watched items; kept, just not in the menu.
    path("journal/feed", views.journal, name="journal"),
    path("serviceworker.js", views.service_worker, name="service_worker"),
]
