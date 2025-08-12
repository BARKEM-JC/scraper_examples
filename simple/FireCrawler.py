import os

from firecrawl import FirecrawlApp
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()

def crawl(urls):
    app = FirecrawlApp(api_key=os.getenv("FIRECRAWL_API_KEY"))

    class ExtractSchema(BaseModel):
        business_contact_emails: list[str]

    params = FirecrawlApp.ExtractParams(
        prompt='Extract the business contact emails',
        schema=ExtractSchema.model_json_schema()
    )

    data = app.extract(urls, params)

    all_emails = []
    for item in data:
        emails = item.get('business_contact_emails', [])
        all_emails.extend(emails)
    print("Extracted emails for URLS:\n" + "\n".join(urls))
    print("\n".join(all_emails))
    return all_emails
