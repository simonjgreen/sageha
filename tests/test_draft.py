"""Publishing must stay manual even on retried builds."""

import pytest

from scripts.draft import prepare

SHA = "a" * 40
TAG = "v1.6.0rc1"
DRAFT = {
    "id": 1,
    "draft": True,
    "tag_name": TAG,
    "target_commitish": SHA,
    "prerelease": True,
    "assets": [],
}


@pytest.mark.parametrize(
    "releases,sha",
    [
        ([DRAFT, DRAFT], SHA),
        ([dict(DRAFT, draft=False)], SHA),
        ([], "b" * 40),
        ([dict(DRAFT, target_commitish="main")], None),
        ([dict(DRAFT, prerelease=False)], SHA),
        (
            [dict(DRAFT, assets=[{"name": "sagecoffee.zip", "digest": "sha256:old"}])],
            SHA,
        ),
    ],
)
def test_refuse_collision(releases, sha):
    with pytest.raises(ValueError):
        prepare(TAG, SHA, sha, releases, "sha256:new")


def test_new_and_retry():
    assert prepare(TAG, SHA, None, [], "sha256:new") == ("create", None)
    assert prepare(TAG, SHA, SHA, [DRAFT], "sha256:new") == ("upload", 1)
    existing = dict(DRAFT, assets=[{"name": "sagecoffee.zip", "digest": "sha256:new"}])
    assert prepare(TAG, SHA, SHA, [existing], "sha256:new") == ("done", 1)
