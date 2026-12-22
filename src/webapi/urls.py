"""Routes for the web API, mounted at /apis/web/v1/."""

from django.urls import path

from webapi import (
    activity_views,
    auth_views,
    entity_views,
    export_views,
    listens_views,
    search_views,
    stats_views,
    top_views,
)

urlpatterns = [
    path("login", auth_views.login_view, name="webapi_login"),
    path("logout", auth_views.logout_view, name="webapi_logout"),
    path("config", auth_views.config, name="webapi_config"),
    path("health", auth_views.health, name="webapi_health"),
    path("listens", listens_views.listens, name="webapi_listens"),
    path("export", export_views.export, name="webapi_export"),
    path("now-playing", listens_views.now_playing, name="webapi_now_playing"),
    path("top/tracks", top_views.top_tracks, name="webapi_top_tracks"),
    path("top/albums", top_views.top_albums, name="webapi_top_albums"),
    path("top/artists", top_views.top_artists, name="webapi_top_artists"),
    path("stats", stats_views.stats, name="webapi_stats"),
    path("summary", stats_views.summary, name="webapi_summary"),
    path("first-activity", activity_views.first_activity, name="webapi_first_activity"),
    path(
        "listen-activity", activity_views.listen_activity, name="webapi_listen_activity"
    ),
    path("search", search_views.search, name="webapi_search"),
]

for kind in ("artists", "albums", "tracks"):
    views = [("", entity_views.detail), ("/aliases", entity_views.aliases)]
    views.append(("/interest", entity_views.interest))
    if kind != "artists":
        views.append(("/artists", entity_views.artists))
    urlpatterns += [
        path(f"{kind[:-1]}/<int:pk>{suffix}", view, {"kind": kind})
        for suffix, view in views
    ]
