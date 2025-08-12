from scrapy import Item, Field
from datetime import datetime
from typing import Optional, List, Dict
from itemloaders.processors import TakeFirst, Join, MapCompose
from w3lib.html import remove_tags, strip_html5_whitespace


def clean_text(text: str) -> str:
    """Clean and normalize text fields"""
    if not text:
        return ''
    text = strip_html5_whitespace(remove_tags(str(text)))
    return ' '.join(text.split()).strip()


def normalize_email(email: str) -> Optional[str]:
    """Standardize email format"""
    if not email:
        return None
    email = email.lower().strip()
    if '@' not in email:
        return None
    local, domain = email.split('@', 1)
    local = local.replace('.', '')  # Gmail-style normalization
    return f"{local}@{domain}"


def normalize_phone(phone: str) -> Optional[str]:
    """Standardize phone number format"""
    if not phone:
        return None
    # Remove all non-digit characters except leading +
    digits = ''.join(
        c for c in phone if c.isdigit() or (c == '+' and not any(char in phone for char in phone[phone.index(c):])))
    # Australian phone normalization logic
    if digits.startswith('61'):
        return f"+{digits}"
    elif digits.startswith('0'):
        return f"+61{digits[1:]}"
    return digits


class ContactItem(Item):
    # Core Contact Information
    primary_business_name = Field(
        input_processor=MapCompose(clean_text),
        output_processor=TakeFirst()
    )
    alternative_business_names = Field(
        input_processor=MapCompose(clean_text),
        output_processor=Join('; ')
    )
    emails = Field(
        input_processor=MapCompose(normalize_email),
        output_processor=lambda x: list(set(filter(None, x)))
    )
    phone_numbers = Field(
        input_processor=MapCompose(normalize_phone),
        output_processor=lambda x: list(set(filter(None, x)))
    )
    addresses = Field(
        input_processor=MapCompose(clean_text),
        output_processor=Join('\n\n')
    )

    # Source Tracking
    source_url = Field(
        output_processor=TakeFirst()
    )
    found_on_pages = Field(
        output_processor=lambda x: list(set(x))
    )
    discovery_date = Field(
        output_processor=TakeFirst()
    )

    # Business Metadata
    business_category = Field(
        input_processor=MapCompose(clean_text),
        output_processor=TakeFirst()
    )
    business_description = Field(
        input_processor=MapCompose(clean_text),
        output_processor=Join(' ')
    )
    social_media_links = Field(
        output_processor=lambda x: {k: v for k, v in x.items() if v}
    )

    # Technical Metadata
    extraction_method = Field(
        output_processor=TakeFirst()
    )  # e.g., "structured", "regex", "manual"
    confidence_score = Field(
        output_processor=TakeFirst()
    )  # 0-100 scale

    # Verification Status
    verified = Field(
        output_processor=TakeFirst()
    )
    last_verification_date = Field(
        output_processor=TakeFirst()
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'discovery_date' not in self:
            self['discovery_date'] = datetime.utcnow().isoformat()
        if 'verified' not in self:
            self['verified'] = False
        if 'confidence_score' not in self:
            self['confidence_score'] = 80  # Default confidence

    def to_dict(self):
        """Convert item to dictionary with cleaned values"""
        return {
            'primary_business_name': self.get('primary_business_name', '').strip(),
            'alternative_business_names': [
                name.strip() for name in
                self.get('alternative_business_names', '').split(';')
                if name.strip()
            ],
            'emails': self.get('emails', []),
            'phone_numbers': self.get('phone_numbers', []),
            'addresses': [
                addr.strip() for addr in
                self.get('addresses', '').split('\n\n')
                if addr.strip()
            ],
            'metadata': {
                'source': self.get('source_url', ''),
                'discovery_date': self.get('discovery_date'),
                'confidence': self.get('confidence_score', 0)
            }
        }
