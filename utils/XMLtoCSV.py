import xml.etree.ElementTree as ET
import sqlite3

# Connect to SQLite database (or create it if it doesn't exist)
conn = sqlite3.connect('business_data.db', isolation_level=None)
cursor = conn.cursor()

# Create a table to store the business information
cursor.execute('''
    CREATE TABLE IF NOT EXISTS BusinessInfo (
        id INTEGER PRIMARY KEY,
        business_name TEXT,
        state TEXT,
        post_code TEXT
    )
''')

# Use iterparse to handle large files
context = ET.iterparse('../20250416_Public20.xml', events=('end',))

# Keep track of the current element
for event, elem in context:
    if elem.tag == 'ABR':
        business_name = None
        state = None
        post_code = None

        # Check for MainEntity first (most likely to contain business names)
        main_entity = elem.find('.//MainEntity')
        if main_entity is not None:
            # Attempt to find a business name in the MainEntity
            business_name_elem = main_entity.find('.//NonIndividualName/NonIndividualNameText')
            if business_name_elem is not None:
                business_name = business_name_elem.text

            # Extract the address details
            address_elem = main_entity.find('.//BusinessAddress/AddressDetails')
            if address_elem is not None:
                state_elem = address_elem.find('State')
                post_code_elem = address_elem.find('Postcode')
                if state_elem is not None:
                    state = state_elem.text
                if post_code_elem is not None:
                    post_code = post_code_elem.text

        # Check for OtherEntity names (e.g., business names) if MainEntity is not present
        if not business_name:
            other_entities = elem.findall('.//OtherEntity')
            for other_entity in other_entities:
                non_individual_name_elem = other_entity.find('.//NonIndividualName/NonIndividualNameText')
                if non_individual_name_elem is not None:
                    business_name = non_individual_name_elem.text

                    # Use the address from MainEntity since OtherEntity doesn't provide it
                    if main_entity is not None and address_elem is not None:
                        state_elem = address_elem.find('State')
                        post_code_elem = address_elem.find('Postcode')
                        if state_elem is not None:
                            state = state_elem.text
                        if post_code_elem is not None:
                            post_code = post_code_elem.text

        # Insert the extracted data into the SQLite database if business name is found
        if business_name:
            cursor.execute('''
                INSERT INTO BusinessInfo (business_name, state, post_code)
                VALUES (?, ?, ?)
            ''', (business_name, state, post_code))

        # Clear the element from memory
        elem.clear()

# Commit the transaction and close the connection
conn.commit()
conn.close()
