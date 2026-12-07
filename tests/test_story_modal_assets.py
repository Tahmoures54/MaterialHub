from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_story_modal_markup_matches_existing_landing_assets():
    partial = (ROOT / "templates" / "_materialhub_story.html").read_text(encoding="utf-8")
    landing_css = (ROOT / "static" / "css" / "landing.css").read_text(encoding="utf-8")
    homepage = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")

    assert 'class="lp-story-modal"' in partial
    assert 'class="lp-story-panel"' in partial
    assert ".lp-story-modal" in landing_css
    assert ".lp-story-panel" in landing_css
    assert "story.querySelector('.lp-story-panel')" in homepage
    assert 'a[href="#materialhub-story"]' in homepage

    # The partial must not depend on assets that are not part of this repository.
    assert "story-modal.css" not in partial
    assert "story-modal.js" not in partial
    assert "symbols.svg" not in partial
