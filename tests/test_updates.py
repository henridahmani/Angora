import httpx

from agora import updates

EXPECTED_ITEMS = len(updates.TOPICS) + len(updates.WATCHED_REPOS) + len(updates.HF_FILTERS)


def scan_client(*, extra=False, fail_all=False):
    def handler(request):
        if fail_all:
            return httpx.Response(500, json={"message": "boom"})
        url = str(request.url)
        if "search/repositories" in url:
            items = []
            query = request.url.params.get("q", "")
            slug = query.split("topic:")[1].split()[0]
            items.append(
                {
                    "full_name": f"open/{slug}",
                    "html_url": f"https://github.com/open/{slug}",
                    "description": f"projet {slug}",
                    "stargazers_count": 1200,
                    "updated_at": "2026-01-01T00:00:00Z",
                }
            )
            if extra and slug == "llm":
                items.append(
                    {
                        "full_name": "brand/new-ai",
                        "html_url": "https://github.com/brand/new-ai",
                        "description": "tout nouveau modèle",
                        "stargazers_count": 42,
                        "updated_at": "2026-02-01T00:00:00Z",
                    }
                )
            return httpx.Response(200, json={"items": items})
        if "/releases/latest" in url:
            repo = url.split("api.github.com/repos/")[1].split("/releases")[0]
            return httpx.Response(
                200,
                json={
                    "tag_name": "v9.9",
                    "html_url": f"https://github.com/{repo}/releases/v9.9",
                    "body": "nouveautés",
                    "name": "v9.9",
                    "published_at": "2026-01-03T00:00:00Z",
                },
            )
        if "huggingface.co/api/models" in url:
            pipeline = request.url.params.get("filter")
            return httpx.Response(
                200,
                json=[{"id": f"org/{pipeline}-model", "likes": 10, "downloads": 500, "tags": ["tag"]}],
            )
        return httpx.Response(404, json={"message": "inconnu"})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_scan_collects_sources_and_notifies_once(store):
    client = scan_client()
    first = await updates.scan(store, client=client)

    assert first["errors"] == []
    assert first["found"] == EXPECTED_ITEMS
    assert first["new_count"] == EXPECTED_ITEMS
    assert store.last_scan()["found"] == EXPECTED_ITEMS

    notifications = store.notifications()
    assert len(notifications) == 1
    assert notifications[0]["title"] == "Veille installée"

    second = await updates.scan(store, client=client)
    assert second["found"] == EXPECTED_ITEMS
    assert second["new_count"] == 0
    assert len(store.notifications()) == 1


async def test_new_discovery_becomes_a_notification(store):
    await updates.scan(store, client=scan_client())

    summary = await updates.scan(store, client=scan_client(extra=True))
    assert summary["new_count"] == 1

    titles = [notification["title"] for notification in store.notifications()]
    assert any("brand/new-ai" in title for title in titles)
    assert any("Nouveauté" in title or "nouveauté" in title for title in titles)
    item = summary["items"][0]
    assert item["url"] == "https://github.com/brand/new-ai"
    assert item["source"] == "GitHub"


async def test_partial_failure_keeps_partial_results(store):
    def handler(request):
        if "api.github.com" in str(request.url):
            return httpx.Response(500, json={"message": "rate limited"})
        pipeline = request.url.params.get("filter")
        return httpx.Response(
            200, json=[{"id": f"org/{pipeline}", "likes": 1, "downloads": 2, "tags": ["x"]}]
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    summary = await updates.scan(store, client=client)

    assert summary["found"] == len(updates.HF_FILTERS)
    assert summary["errors"]
    assert any("GitHub" in error for error in summary["errors"])


async def test_total_failure_is_notified(store):
    summary = await updates.scan(store, client=scan_client(fail_all=True))

    assert summary["found"] == 0
    assert summary["errors"]
    notifications = store.notifications()
    assert any(notification["title"] == "Veille impossible pour le moment" for notification in notifications)


async def test_scan_without_notify_creates_nothing(store):
    summary = await updates.scan(store, client=scan_client(), notify=False)
    assert summary["found"] == EXPECTED_ITEMS
    assert store.notifications() == []


async def test_scan_client_follows_redirects():
    client = updates._new_client()
    assert client.follow_redirects is True
    await client.aclose()


async def test_duplicates_are_merged_and_redirects_followed(store):
    def handler(request):
        url = str(request.url)
        if "search/repositories" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "full_name": "open/duplicat",
                            "html_url": "https://github.com/open/duplicat",
                            "description": "même dépôt dans deux thèmes",
                            "stargazers_count": 42,
                            "updated_at": "2026-01-01T00:00:00Z",
                        }
                    ]
                },
            )
        if "/releases/latest" in url:
            if "/ollama/ollama/" in url:
                return httpx.Response(
                    301, headers={"location": "https://api.github.com/repos/ollama/ollama-new/releases/latest"}
                )
            return httpx.Response(200, json={"tag_name": "v1", "html_url": "https://github.com/x/y/releases/v1"})
        return httpx.Response(200, json=[])

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True)
    summary = await updates.scan(store, client=client)

    assert summary["errors"] == []
    assert summary["found"] == 1 + len(updates.WATCHED_REPOS)


def test_release_notes_are_cleaned():
    cleaned = updates._plain("## What's Changed\n* Fix [portable release](https://x.y) CI\n* Add `--flag`")
    assert "#" not in cleaned
    assert "portable release" in cleaned
    assert "https://x.y" not in cleaned
    assert cleaned.startswith("What's Changed • Fix")
    assert updates._plain(None) == "" and updates._plain("") == ""
