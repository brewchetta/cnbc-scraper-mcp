# Notes

## Idea for tomorrow: use CNBC quote pages to find company articles

A company's stock ticker gives us a CNBC page that lists articles related to it:

    https://www.cnbc.com/quotes/<TICKER>

Example: https://www.cnbc.com/quotes/XEL has links to articles related to Xcel Energy.

### Why
`get_company_news` finds articles by matching the company name, aliases or ticker in
CNBC sitemap URLs and headline metadata. For Xcel Energy (XEL) it returned 0 articles
over both 3-month and 12-month windows, even though CNBC does cover the company.
The quote page already links related articles, so it may find ones whose URL and
headline don't contain the company name.

### Possible next steps (not started)
- Given a ticker, fetch `https://www.cnbc.com/quotes/<TICKER>` and pull out the related article links.
- Pass those links to `fetch_article` to get the full text.
- Check whether the article list is in the served HTML or loaded later by JavaScript or an API.
- Check that scraping the quote page is permitted.
- Consider using this as a fallback, or merging its results with the sitemap search.
