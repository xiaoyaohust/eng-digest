"""
Tests for which digest formats are written to disk.
"""

from datetime import datetime
from types import SimpleNamespace

from eng_digest.cli import render_digest, save_digest


def make_config(tmp_path, output_type="markdown"):
    return SimpleNamespace(output=SimpleNamespace(type=output_type, path=str(tmp_path / "digests")))


def test_default_output_skips_html_file_but_still_renders_it(tmp_path, monkeypatch, sample_summaries):
    monkeypatch.chdir(tmp_path)
    config = make_config(tmp_path)

    digests = render_digest(sample_summaries, config)
    saved = save_digest(digests, config)

    # Email delivery still needs the rendered HTML.
    assert "<html" in digests["html"]
    today = datetime.now().strftime("%Y-%m-%d")
    digest_dir = tmp_path / "digests"
    assert (digest_dir / f"digest-{today}.md").exists()
    assert not (digest_dir / f"digest-{today}.html").exists()
    assert (tmp_path / "rss.xml").exists()
    assert not any(path.endswith(".html") for path in saved)


def test_html_output_type_still_writes_html_file(tmp_path, monkeypatch, sample_summaries):
    monkeypatch.chdir(tmp_path)
    config = make_config(tmp_path, output_type="html")

    save_digest(render_digest(sample_summaries, config), config)

    today = datetime.now().strftime("%Y-%m-%d")
    assert (tmp_path / "digests" / f"digest-{today}.html").exists()
    assert (tmp_path / "digests" / f"digest-{today}.md").exists()


def test_send_renders_html_when_only_markdown_was_saved(tmp_path, monkeypatch):
    import eng_digest.cli as cli
    import eng_digest.email_sender as email_sender

    (tmp_path / "digest-2026-12-15.md").write_text("# Digest\n", encoding="utf-8")
    config = SimpleNamespace(output=SimpleNamespace(
        type="markdown",
        path=str(tmp_path),
        email=SimpleNamespace(enabled=True, to_emails=["reader@example.com"]),
    ))
    monkeypatch.setattr(cli, "load_config", lambda _path: config)

    class FakeDatabase:
        def get_recent_articles(self, limit):
            return [{"title": "Kept Article", "summary": "A summary.", "url": "https://example.com/a",
                     "source": "Blog A", "published": None}]

        def close(self):
            pass

    sent = {}

    class FakeSender:
        def send_digest(self, summaries, html_content):
            sent["html"] = html_content
            return True

    monkeypatch.setattr(cli, "ArticleDatabase", FakeDatabase)
    monkeypatch.setattr(email_sender.EmailSender, "from_config", staticmethod(lambda _config: FakeSender()))

    cli.send_email("config.yml", "2026-12-15")

    assert "<html" in sent["html"]
    assert "Kept Article" in sent["html"]
