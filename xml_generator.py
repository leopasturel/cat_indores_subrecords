import os
import pandas as pd
import gspread
import re
from functions import utils
import sqlite3

# Connect to db
conn = sqlite3.connect('catalogue_Tara.db')

# Create tables if necessary
utils.create_table_main()
utils.create_table_repeatable()

# Retrieve data 
df_main = pd.read_sql_query("SELECT * FROM MAIN_MainInformation", conn)
df_items = pd.read_sql_query("SELECT * FROM REPI_RepeatableInformation", conn)
conn.close()

# # Enter credentials to connect to google workspace
# gc = gspread.service_account(filename='credentials_TaraCatalogue.json')

# # Retrieve the data from the google sheet
# sheet_tara_information = gc.open('Tara_information_catalogue')

# # Retrieve information for the main data and the repeatable data
# data_main = sheet_tara_information.worksheet('information_main').get_all_records()
# data_items = sheet_tara_information.worksheet('information_repeatable_items').get_all_records()

# # Create the datasets
# df_main = pd.DataFrame(data_main)
# df_items = pd.DataFrame(data_items)

# # Remove 'NA' and nan values
# df_main = df_main.replace('NA', '').fillna('')
# df_items = df_items.replace('NA', '').fillna('')

template_link_item = '''
               <gmd:onLine>
                  <gmd:CI_OnlineResource>
                     <gmd:linkage>
                        <gmd:URL>$__ItemLink__$</gmd:URL>
                     </gmd:linkage>
                     <gmd:protocol>
                        <gco:CharacterString>WWW:LINK-1.0-http--link</gco:CharacterString>
                     </gmd:protocol>
                     <gmd:name>
                        <gco:CharacterString>$__ItemName__$</gco:CharacterString>
                     </gmd:name>
                     <gmd:description>
                        <gco:CharacterString>$__ItemDescription__$</gco:CharacterString>
                     </gmd:description>
                  </gmd:CI_OnlineResource>
               </gmd:onLine>'''

template_keyword_item = '''
               <gmd:keyword>
                  <gco:CharacterString>$__ItemName__$</gco:CharacterString>
               </gmd:keyword>'''

template_keyword_item_SeaRegion = '''
               <gmd:keyword>
                  <gco:CharacterString>$__ItemNameSeaRegion__$</gco:CharacterString>
               </gmd:keyword>'''


def add_xml_item(dataframe:pd.DataFrame, row:pd.Series, template_item:str):
    # Replace any placeholders in the template with actual data
    for column in dataframe.columns:
        placeholder = f'$__{column}__$'
        item = str(row[column])
        template_item = template_item.replace(placeholder, item)
        # print(placeholder, '->', item)
    return template_item


# Import the xml template

with open('Tara_template.xml', 'r') as file:
    template = file.read()

    # Generate XML files for each row in the data
    for index, row in df_main.iterrows():

        # Continue process only if there is a given ParentIdentifier
        if row['ParentIdentifier'] and row['Active'] == 1 and row['Archived'] == 0:
            xml_file = add_xml_item(df_main, row, template)

            if not row['UniqueIdentifier']:
                # Add the date of the day as date of creation of the record 
                xml_file = xml_file.replace('$__XMLCreationDate__$', utils.date_now())

            # Generate links for the XML file
            xml_links = ''
            xml_keywords_descriptive = ''
            xml_keywords_sea_region = ''
            for _, row_item in df_items.iterrows():

                # Check if the UniqueCodeSheet in the main data matches the UniqueCodeSheet in the links data
                if row['UniqueCodeSheet'] == row_item['UniqueCodeSheet']:

                    # Check if the ItemLocation in the links data is 'LinkInfo'. It corresponds to the list of links.
                    if row_item['ItemLocation'] == 'LinkInfo':
                        xml_links += add_xml_item(df_items, row_item, template_link_item)


                    if row_item['ItemLocation'] == 'KeywordDescriptive':
                        xml_keywords_descriptive += add_xml_item(df_items, row_item, template_keyword_item)


                    if row_item['ItemLocation'] == 'KeywordSeaRegion':
                        xml_keywords_sea_region += add_xml_item(df_items, row_item, template_keyword_item_SeaRegion)


            if xml_links != template_link_item:
                # print('There are links for this item page.')
                xml_file = xml_file.replace('$__RessourceItem__$', xml_links)
            else:
                # print('There was no links for this item page.')
                xml_file = xml_file.replace('$__RessourceItem__$', '')


            if xml_keywords_descriptive != template_keyword_item:
                # print('There are descriptive keywords for this item page.')
                xml_file = xml_file.replace('$__KeywordItem__$', xml_keywords_descriptive)
            else:
                # print('There was no descriptive keywords for this item page.')
                xml_file = xml_file.replace('$__KeywordItem__$', '')


            if xml_keywords_sea_region != template_keyword_item:
                # print('There are sea region keywords for this item page.')
                xml_file = xml_file.replace('$__KeywordSeaRegion__$', xml_keywords_sea_region)
            else:
                # print('There was no sea region keywords for this item page.')
                xml_file = xml_file.replace('$__KeywordSeaRegion__$', '')


            regex = re.compile('[^0-9a-zA-Z]+')
            # output_filename = regex.sub('_', str(row['Title']).replace('', str(index)).lower())
            output_filename = regex.sub('_', str([row['Title'] if row['Title'] else index][0]).lower())


            # Save the generated XML file
            with open(f'xml_output/output_{output_filename}.xml', 'w') as output_file:
                output_file.write(xml_file)

