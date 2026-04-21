import pytest
import requests
import responses as rsps

import src.app as app

BASE_URL = "https://example.com/vacancies/"


def html(*links):
    """Build a minimal HTML page with the given (href, text) anchor pairs."""
    anchors = "".join(f'<a href="{href}">{text}</a>' for href, text in links)
    return f"<html><body>{anchors}</body></html>"


@rsps.activate
def test_returns_vacancy_links():
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/vacancies/currentjob_vacancies_teacher.pdf", "Class Teacher"),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    assert result == [{
        "url": "https://example.com/vacancies/currentjob_vacancies_teacher.pdf",
        "text": "Class Teacher",
    }]


@rsps.activate
def test_returns_any_link_under_vacancies_path():
    """Any /vacancies/* path is included, not just currentjob_vacancies_*."""
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/vacancies/some-other-page", "Other Page"),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    assert len(result) == 1
    assert result[0]["url"] == "https://example.com/vacancies/some-other-page"


@rsps.activate
def test_ignores_links_outside_vacancies_path():
    """Links to /about/, /contact/ etc. are silently ignored."""
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/about/", "About"),
        ("/contact/", "Contact"),
        ("/vacancies/job.pdf", "A Job"),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    assert len(result) == 1
    assert result[0]["text"] == "A Job"


@rsps.activate
def test_deduplicates_same_url_keeps_first_text():
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/vacancies/job.pdf", "First Text"),
        ("/vacancies/job.pdf", "Second Text"),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    assert len(result) == 1
    assert result[0]["text"] == "First Text"


@rsps.activate
def test_resolves_relative_urls_to_absolute():
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/vacancies/job.pdf", "Job"),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    assert result[0]["url"] == "https://example.com/vacancies/job.pdf"


@rsps.activate
def test_returns_results_sorted_by_url():
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/vacancies/z-job.pdf", "Z Job"),
        ("/vacancies/a-job.pdf", "A Job"),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    urls = [r["url"] for r in result]
    assert urls == sorted(urls)


@rsps.activate
def test_empty_page_returns_empty_list():
    rsps.add(rsps.GET, BASE_URL, body="<html><body></body></html>")
    assert app.fetch_vacancy_links(BASE_URL) == []


@rsps.activate
def test_raises_on_http_error():
    rsps.add(rsps.GET, BASE_URL, status=404)
    with pytest.raises(requests.exceptions.HTTPError):
        app.fetch_vacancy_links(BASE_URL)


@rsps.activate
def test_normalises_whitespace_in_link_text():
    rsps.add(rsps.GET, BASE_URL, body=html(
        ("/vacancies/job.pdf", "  Class\n  Teacher  "),
    ))
    result = app.fetch_vacancy_links(BASE_URL)
    assert result[0]["text"] == "Class Teacher"
