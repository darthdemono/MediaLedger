# Koito-compatible API keys

MediaLedger accepts ListenBrainz-style submissions from scrobblers. Keys are now scoped and stored hashed.

## Keys

Create a key on **Settings > API keys** (the secret is shown once), or from the shell:

```
python src/manage.py apikey create --user NAME --name laptop --scope listens:submit,listens:read --expires 90d --json
python src/manage.py apikey list --json
python src/manage.py apikey revoke KEY_ID --json
python src/manage.py apikey rotate KEY_ID --json
```

A key looks like `mlk_<8 hex>_<32 url-safe chars>`. Only a sha256 of the secret is stored.

## Scopes

`listens:submit`, `listens:read`, `library:read`, `library:write`, `profile:read`, `keys:manage`. A new key gets `listens:submit` and `listens:read`. Legacy user tokens keep working with every scope except `keys:manage`.

A missing scope returns 403 with `{"error": "missing scope", "scope": "..."}`.

## Headers

`Authorization: Token <key>`, `Authorization: Bearer <key>` or `X-API-Key: <key>`.

## Endpoints

| Method | Path | Scope |
|---|---|---|
| GET | `/apis/web/v1/user` | `profile:read` (who the key belongs to, its scopes and expiry) |
| GET | `/apis/web/v1/user/apikeys` | `keys:manage` (no secrets) |
| POST | `/apis/web/v1/user/apikeys` | `keys:manage` (201, secret returned once) |
| DELETE | `/apis/web/v1/user/apikeys/{id}` | `keys:manage` (204, revokes) |

A logged-in session passes any scope; its unsafe requests need the usual CSRF token.

## Check a key with unv

```
unv exec --entry MEDIALEDGER_API_KEY -- curl -H "Authorization: Token $MEDIALEDGER_API_KEY" https://HOST/apis/web/v1/user
```
