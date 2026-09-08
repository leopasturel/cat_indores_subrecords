#########################################################################################################################
# Useful functions to work with the data and generate the XML files
#########################################################################################################################


import pandas as pd
import time
import requests
from datetime import datetime, timezone
from geopy.geocoders import Nominatim
from shapely.geometry import box
import sqlite3


#################################
#### Useful in every scripts ####
#################################

def datetime_now():
    return datetime.now(timezone.utc).astimezone().strftime('%Y%m%d_%H%M%S')

def date_now():
    return datetime.now(timezone.utc).astimezone().strftime('%Y-%m-%d')


def check_if_exists(df: pd.DataFrame, value: any, column_name: str) -> tuple[int, bool]:
    """
    Check if a given entry already exists in the DataFrame based on a specific value in a given column.

    Input:
        df (pd.DataFrame): The DataFrame to check for the existence of the entry.
        value (any): The value to check for in the DataFrame.
        column_name (str): The column name containing the values.
    
    Output:
        index (int): The index of the entry if it exists, or the next available index if it does not exist.
        new_entry (bool): Boolean indicating whether the entry is new (True) or already exists (False).
    """
    # Check if the entry already exists in the sheet
    if value in df[column_name].values:
        new_entry = False
        index = df.index[df[column_name] == value][0]
    else:
        new_entry = True
        index = len(df)

    return index, new_entry


#########################################
#### Useful in prepare_tables script ####
#########################################

def retrieve_data_from_sample_event(df_target: pd.DataFrame, df_event: pd.DataFrame, df_sample: pd.DataFrame, groupby_clause: list) -> pd.DataFrame:
    """
    Retrieve data of interests from sample df and event df.

    Input:
        df_target: (pd.Dataframe) DataFrame to store the results.
        df_event: (pd.Dataframe) DataFrame containing event data.
        df_sample: (pd.Dataframe) DataFrame containing sample data.
        groupby_clause: (list) List of columns to group by. The last item of the list should be the column to count.
    
    Output:t
        df_target: (pd.Dataframe) DataFrame containing the results.

    Example of use:
        TO_station = utils.retrieve_data_from_sample_event(df_target=TO_station, df_event=TO_event, df_sample=TO_sample, groupby_clause=['leg', 'station'])

    """

    unique_id = groupby_clause[-1]

    # Compute min max latitude and longitude for each row in the TO_event table
    df_event['lat_min_row'] = df_event[['latitude_begin', 'latitude_end']].min(axis=1)
    df_event['lat_max_row'] = df_event[['latitude_begin', 'latitude_end']].max(axis=1)
    df_event['lon_min_row'] = df_event[['longitude_begin', 'longitude_end']].min(axis=1)
    df_event['lon_max_row'] = df_event[['longitude_begin', 'longitude_end']].max(axis=1)

    # Retrieve min/max lat/long values from sample file
    event_subset = df_event.groupby(groupby_clause).agg(
        latitude_min=('lat_min_row', 'min'),
        latitude_max=('lat_max_row', 'max'),
        longitude_min=('lon_min_row', 'min'),
        longitude_max=('lon_max_row', 'max'),
        event_count=(unique_id, 'count')
    ).reset_index()
    df_target = df_target.merge(event_subset, how='left', on=groupby_clause)

    # Count number of sample
    sample_subset = df_sample.groupby(groupby_clause).agg(
        sample_count=(unique_id, 'count')
    ).reset_index()
    df_target = df_target.merge(sample_subset, how='left', on=groupby_clause)

    # Switch column types to int
    df_target[['event_count', 'sample_count']] = df_target[['event_count', 'sample_count']].fillna(0).astype(int)

    return df_target



def get_city_location(file_path: str, df_with_cities: pd.DataFrame, agent_name: str) -> None:
    """
    Retrieve the latitude and longitude of all cities in the df_with_cities DataFrame and save them in a file. If a file already exists, use it as a base to avoid retrieving the same city multiple times.
    
    !! If a city is not found, it will be skipped. You should manually change that city name in your original file and rerun the function.

    Input:
        file_path: str, path to the file where the city locations will be saved
        df_with_cities: pd.DataFrame, DataFrame containing the cities to retrieve locations for
        agent_name: str, name of the user agent to use for the geolocator (default is 'your_name')
    
    Output:
        None: A file containing the city locations will be saved at the specified file_path.

    Example of use:
        file_path = 'data/Cities_Location.tsv'
        utils.get_city_location(file_path, TO_leg, agent_name='your_name')
    """

    geolocator = Nominatim(user_agent=agent_name)

    # Retrieve all cities from your file
    try:
        df_cities = pd.read_csv(file_path, sep='\t').fillna('')
    except FileNotFoundError:
        # If no file is found, create one
        df_cities = pd.DataFrame(columns=['City', 'Latitude', 'Longitude'])


    list_cities = pd.Series(pd.concat([df_with_cities['locality_from_port'], df_with_cities['locality_to_port']]).unique()).dropna().tolist()

    for city in list_cities:

        # Check if the city already exists in the df
        index, new_entry = check_if_exists(df_cities, city, 'City')

        if new_entry:
            # Add new city in the df
            df_cities.loc[index, 'City'] = city

        elif not new_entry and (not (df_cities.loc[index, 'Latitude']) or (not df_cities.loc[index, 'Longitude'])):
            # If row is missing latitude or longitude, run the geolocator again
            pass
        
        else:
            # Otherwise, go to the next city
            continue

        print('Retrieving location for ', city)
        try:
            # Retrieve city location        
            location_city = geolocator.geocode(city, timeout = 5)
            time.sleep(1)

            # Add latitude and longitude to the dataframe
            df_cities.loc[index, 'Latitude'] = location_city.latitude
            df_cities.loc[index, 'Longitude'] = location_city.longitude
        except Exception as e:
            print(f'Could not retrieve lat/long for city {city} with exception, ', e)


    # Save city location
    df_cities.to_csv(file_path, sep='\t', index=False)



def project_has_images(project_id: int, fromdate: str, todate: str) -> bool:
    """
    Check if a project has images in the given date range.
    Input:
        - project_id: int, the project ID
        - fromdate: str, the start date in 'YYYY-MM-DD' format
        - todate: str, the end date in 'YYYY-MM-DD' format
    Output:
        - bool, True if the project has images in the date range, False otherwise

    Example:
    projects = [
        (397, "2009-11-21", "2009-11-21"),
        (412, "2009-11-21", "2009-11-21"),
    ]

    for pid, fd, td in projects:
        print(pid, fd, td, "->", "HAS images" if project_has_images(pid, fd, td) else "no images")

    """
    url = f"https://ecotaxa.obs-vlfr.fr/api/object_set/{project_id}/query"
    params = {"fields": "obj.objid", "window_size": 1}
    body = {"fromdate": fromdate, "todate": todate}
    data = requests.post(url, params=params, json=body, timeout=30).json()

    return len(data["object_ids"]) > 0



######################################
#### Useful in fill_sheets script ####
######################################

def create_or_update_entry(df_target: pd.DataFrame, index_target: int, column_target: str, row_source: pd.Series = '', column_source: str = '', value_source: any = '', update_only_if_empty: bool = True) -> bool:
    """
    Create or update an entry in the target DataFrame.

    Input:
        df_target (pd.DataFrame): The target DataFrame.
        index_target (int): The index of the row to update.
        column_target (str): The column to update.
        row_source (pd.Series, optional): The source row to copy the value from.
        column_source (str, optional): The source column to copy the value from.
        value_source (any, optional): The value to set in the target cell.
        update_only_if_empty (bool, optional): Update only if the target cell is empty.

    Output:
        bool: True if the entry was updated, False otherwise.
    """

    # If no value is given to update, pass
    if not value_source and (not row_source and not column_source):
        # print(f'We did not update {column_target} value since nothing was passed as column, index nor value')
        return False

    # Try retrieving the value in dataframe to update
    try:
        actual_value = df_target.loc[index_target, column_target]
    except Exception:
        actual_value = ''

    # If there is already a value in the cell and update_only_if_empty is true, do not update.
    if update_only_if_empty and not (pd.isna(actual_value) or actual_value == ''):
        # print(f'We did not update {column_target} value since another one already exists: {actual_value}')
        return False

    # Retrieve new value
    new_value = value_source if value_source else row_source[column_source]

    # If the old and new value are the same, do not update it.
    if actual_value == new_value:
        # print(f'We did not update {column_target} value since it is the same as the old one: {actual_value} = {new_value}')
        return False
    else:
        df_target.loc[index_target, column_target] = new_value
        # print(f'Value in {column_target} updated as : {df_target.loc[index_target, column_target]}')
        return True



def fill_row(df: pd.DataFrame, index: int, dict_column_value: dict, new_entry: bool, update_only_if_empty: bool, add_followup_info: bool = True, username: str = 'Leo PASTUREL') -> None:
    """
    Fill a row in the DataFrame with values from a dictionary. If the entry is new, it will set the creation date and user. If the entry is updated, it will set the update date and user.

    Input:
        df (pd.DataFrame): The DataFrame to fill.
        index (int): The index of the row to fill.
        dict_column_value (dict): A dictionary where keys are column names and values are the values to set in those columns.
        new_entry (bool): Boolean indicating whether the entry is new (True) or already exists (False).
        update_only_if_empty (bool): Boolean indicating whether to update only if the target cell is empty (True) or to overwrite existing values (False).
        add_followup_info (bool): Whether to add creation and update date and user if set to True. Set to False if you don't want to.
        username (str): name of the user that modifies the row
    Output:
        None: The DataFrame will be modified in place.
    """
    set_updated_entry = set()
    
    for key, values in dict_column_value.items():
        # If values is a list, we need to unpack it and create/update each value in its row
        if type(values) is list:
            for value in values:
                set_updated_entry.add(create_or_update_entry(df_target = df, index_target = index, column_target = key, value_source = value, update_only_if_empty = update_only_if_empty))
        # Otherwise, just call the function to create/update a row
        else:
            set_updated_entry.add(create_or_update_entry(df_target = df, index_target = index, column_target = key, value_source = values, update_only_if_empty = update_only_if_empty))


    if add_followup_info:
        # Determine if the entry is new or updated and set the appropriate date and user
        if new_entry:
            df.loc[index, 'CreationDate'] = datetime_now()
            df.loc[index, 'CreatedBy'] = username

            if 'XMLCreationDate' in df.columns:
                df.loc[index, 'XMLCreationDate'] = date_now()
                
        elif set_updated_entry != {False}:
            df.loc[index, 'UpdateDate'] = datetime_now()
            df.loc[index, 'UpdatedBy'] = username

        df.loc[index, 'Active'] = 1
        df.loc[index, 'Archived'] = 0



def archive_row(df: pd.DataFrame, index: int, username: str = 'Leo PASTUREL') -> None:
    """
    
    """
    df.loc[index, 'Active'] = 0
    df.loc[index, 'Archived'] = 1

    df.loc[index, 'UpdateDate'] = datetime_now()
    df.loc[index, 'UpdatedBy'] = username


def try_series_col_combination(series: pd.Series, column_name: str) -> any:
    """
    Try to retrieve a value from a pandas Series using a column name. If the column name is 'NA', return 'NA'. If the column name is not found, return None.
    """
    output = ''
    if column_name == 'NA':
        output = 'NA'
    elif column_name:
        try:
            output = series[column_name]
        except TypeError:
            pass
    return output


def find_sea_areas(min_lat: float, max_lat: float, min_lon: float, max_lon: float, geo_df: pd.DataFrame) -> list:
    """
    Find the sea areas that intersect with a given bounding box defined by minimum and maximum latitude and longitude.
    
    Input:
        min_lat (float): Minimum latitude of the bounding box.
        max_lat (float): Maximum latitude of the bounding box.
        min_lon (float): Minimum longitude of the bounding box.
        max_lon (float): Maximum longitude of the bounding box.
        geo_df (pd.DataFrame): A GeoDataFrame containing sea area geometries with 'REGION' and 'SUB_REGION' columns.

    Output:
        list: A list of unique sea areas (regions and sub-regions) that intersect with the bounding box.
    """
    leg_bbox = box(min_lon, min_lat, max_lon, max_lat)
    matches = geo_df[geo_df.intersects(leg_bbox)].copy()

    sea_areas = pd.Series(pd.concat([matches["REGION"], matches["SUB_REGION"]]).unique()).dropna().tolist()

    return sea_areas


def access_nested_value_by_path(nested_dictionnary, key_path):
    try:
        for k in key_path:
            nested_dictionnary = nested_dictionnary[k]
        else:
            return nested_dictionnary
    
    except (KeyError, TypeError) as error:
        print('Warning! Error in access_nested_value_by_path:', error)


def create_table_main():

    # Connect to the SQLite database (or create it if it doesn't exist)
    conn = sqlite3.connect('catalogue_Tara.db')

    # Create a cursor object to interact with the database
    cursor = conn.cursor()

    try:
        # SQL query to create the table
        table_creation_query = """
            CREATE TABLE IF NOT EXISTS MAIN_MainInformation (
                UniqueCodeSheet TEXT PRIMARY KEY NOT NULL,
                ParentIdentifier TEXT NOT NULL,
                Title TEXT NOT NULL,
                UniqueIdentifier TEXT,
                Expedition TEXT,
                Abstract TEXT,
                ContactResourceOrganisationName TEXT,
                ContactResourceOrganisationEmail TEXT,
                ContactMetadataOrganisationName TEXT,
                ContactMetadataOrganisationEmail TEXT,
                GraphicOverview TEXT,
                StartDate TEXT,
                EndDate TEXT,
                WestBound REAL,
                EastBound REAL,
                SouthBound REAL,
                NorthBound REAL,
                SupplementaryInformation TEXT,
                XMLCreationDate TEXT,
                Active INT NOT NULL,
                Archived INT NOT NULL,
                CreationDate TEXT NOT NULL,
                CreatedBy TEXT NOT NULL,
                UpdateDate TEXT,
                UpdatedBy TEXT     
            );
        """

        # Execute the table creation query
        cursor.execute(table_creation_query)
        conn.commit()

    except sqlite3.Error as e:
        print("Error while creating table: ", e)
        conn.rollback()


def create_table_repeatable():

    # Connect to the SQLite database (or create it if it doesn't exist)
    conn = sqlite3.connect('catalogue_Tara.db')

    # Create a cursor object to interact with the database
    cursor = conn.cursor()

    try:
        # SQL query to create the table
        table_creation_query = """
            CREATE TABLE IF NOT EXISTS REPI_RepeatableInformation (
                UniqueCodeSheet TEXT NOT NULL,
                ItemLocation TEXT NOT NULL,
                ItemName TEXT NOT NULL,
                ItemNameSeaRegion TEXT NOT NULL,
                UniqueCodeItem PRIMARY KEY NOT NULL,
                ItemLink TEXT,
                ItemDescription TEXT,
                Active INT NOT NULL,
                Archived INT NOT NULL,
                CreationDate TEXT NOT NULL,
                CreatedBy TEXT NOT NULL,
                UpdateDate TEXT,
                UpdatedBy TEXT     
            );
        """

        # Execute the table creation query
        cursor.execute(table_creation_query)
        conn.commit()

    except sqlite3.Error as e:
        print("Error while creating table: ", e)
        conn.rollback()


def insert_or_update_main(df_main):

    # Connect to the SQLite database
    conn = sqlite3.connect('catalogue_Tara.db')

    # Create a cursor object to interact with the database
    cursor = conn.cursor()

    # Add UniqueCodeSheet at the end of it to check the WHERE NOT EXISTS condition
    df_main_insert = df_main.copy()
    df_main_insert['UniqueCodeSheet_Conditional'] = df_main_insert['UniqueCodeSheet']
    
    data_tuples_insert = list(df_main_insert.itertuples(index=False, name=None))  

    try:
        # INSERT statement: insert if UniqueCodeSheet does not exists  
        insert_sql = """  
        INSERT INTO MAIN_MainInformation (UniqueCodeSheet, ParentIdentifier, Title, UniqueIdentifier, Expedition, Abstract, ContactResourceOrganisationName, ContactResourceOrganisationEmail, ContactMetadataOrganisationName, ContactMetadataOrganisationEmail, GraphicOverview, StartDate, EndDate, WestBound, EastBound, SouthBound, NorthBound, SupplementaryInformation, XMLCreationDate, Active, Archived, CreationDate, CreatedBy, UpdateDate, UpdatedBy)
        SELECT
            ?, -- UniqueCodeSheet
            ?, -- ParentIdentifier
            ?, -- Title
            ?, -- UniqueIdentifier
            ?, -- Expedition
            ?, -- Abstract
            ?, -- ContactResourceOrganisationName
            ?, -- ContactResourceOrganisationEmail
            ?, -- ContactMetadataOrganisationName
            ?, -- ContactMetadataOrganisationEmail
            ?, -- GraphicOverview
            ?, -- StartDate
            ?, -- EndDate
            ?, -- WestBound
            ?, -- EastBound
            ?, -- SouthBound
            ?, -- NorthBound
            ?, -- SupplementaryInformation
            ?, -- XMLCreationDate
            ?, -- Active
            ?, -- Archived
            ?, -- CreationDate
            ?, -- CreatedBy
            ?, -- UpdateDate
            ? -- UpdatedBy
        WHERE NOT EXISTS (
            SELECT 1
            FROM MAIN_MainInformation
            WHERE UniqueCodeSheet = ?
        )
        """

        # Run & commit statement
        cursor.executemany(insert_sql, data_tuples_insert)
        conn.commit()
    
    except sqlite3.Error as e:
        print("Error while inserting in table: ", e)
        conn.rollback()


    # Add UniqueCodeSheet and UpdateDate at the end of it to check the WHERE EXISTS condition
    df_main_update = df_main.copy()
    df_main_update['UniqueCodeSheet_Conditional'] = df_main_update['UniqueCodeSheet']
    df_main_update['UpdateDate_Conditional'] = df_main_update['UpdateDate']
    del df_main_update['UniqueCodeSheet']

    data_tuples_update = list(df_main_update.itertuples(index=False, name=None))

    try:
        # UPDATE statement: insert if UniqueCodeSheet does not exists
        update_sql = """  
        UPDATE MAIN_MainInformation SET
            ParentIdentifier = ?,  
            Title = ?,  
            UniqueIdentifier = ?,  
            Expedition = ?,  
            Abstract = ?,  
            ContactResourceOrganisationName = ?,  
            ContactResourceOrganisationEmail = ?,  
            ContactMetadataOrganisationName = ?,  
            ContactMetadataOrganisationEmail = ?,  
            GraphicOverview = ?,  
            StartDate = ?,  
            EndDate = ?,  
            WestBound = ?,  
            EastBound = ?,  
            SouthBound = ?,  
            NorthBound = ?,  
            SupplementaryInformation = ?,  
            XMLCreationDate = ?,  
            Active = ?,  
            Archived = ?,  
            CreationDate = ?,  
            CreatedBy = ?,  
            UpdateDate = ?,  
            UpdatedBy = ?   
        WHERE UniqueCodeSheet = ?
            AND UpdateDate < ?
        """

        # Run & commit statement
        cursor.executemany(update_sql, data_tuples_update)
        conn.commit()

    except sqlite3.Error as e:
        print("Error while updating data: ", e)
        conn.rollback()

    # Close the connection to the database
    conn.close()




def insert_or_update_repeatable(df_repeatable):

    # Connect to the SQLite database
    conn = sqlite3.connect('catalogue_Tara.db')

    # Create a cursor object to interact with the database
    cursor = conn.cursor()

    # Add UniqueCodeItem at the end of it to check the WHERE NOT EXISTS condition
    df_repeatable_insert = df_repeatable.copy()
    df_repeatable_insert['UniqueCodeItem_Conditional'] = df_repeatable_insert['UniqueCodeItem']
    
    data_tuples_insert = list(df_repeatable_insert.itertuples(index=False, name=None))  

    try:
        # INSERT statement: insert if UniqueCodeItem does not exists  
        insert_sql = """  
        INSERT INTO REPI_RepeatableInformation (UniqueCodeSheet, ItemLocation, ItemName, ItemNameSeaRegion, UniqueCodeItem, ItemLink, ItemDescription, Active, Archived, CreationDate, CreatedBy, UpdateDate, UpdatedBy)
        SELECT
            ?, -- UniqueCodeSheet
            ?, -- ItemLocation
            ?, -- ItemName
            ?, -- ItemNameSeaRegion
            ?, -- UniqueCodeItem
            ?, -- ItemLink
            ?, -- ItemDescription
            ?, -- Active
            ?, -- Archived
            ?, -- CreationDate
            ?, -- CreatedBy
            ?, -- UpdateDate
            ? -- UpdatedBy
        WHERE NOT EXISTS (
            SELECT 1
            FROM REPI_RepeatableInformation
            WHERE UniqueCodeItem = ?
        )
        """

        # Run & commit statement
        cursor.executemany(insert_sql, data_tuples_insert)
        conn.commit()
    
    except sqlite3.Error as e:
        print("Error while inserting in table: ", e)
        conn.rollback()


    # Add UniqueCodeItem and UpdateDate at the end of it to check the WHERE EXISTS condition
    df_repeatable_update = df_repeatable.copy()
    df_repeatable_update['UniqueCodeItem_Conditional'] = df_repeatable_insert['UniqueCodeItem']
    df_repeatable_update['UpdateDate_Conditional'] = df_repeatable_update['UpdateDate']
    del df_repeatable_update['UniqueCodeItem']

    data_tuples_update = list(df_repeatable_update.itertuples(index=False, name=None))

    try:
        # UPDATE statement: insert if UniqueCodeSheet does not exists
        update_sql = """  
        UPDATE REPI_RepeatableInformation SET
            UniqueCodeSheet = ?,
            ItemLocation = ?,
            ItemName = ?,
            ItemNameSeaRegion = ?,
            ItemLink = ?,
            ItemDescription = ?,
            Active = ?,
            Archived = ?,
            CreationDate = ?,
            CreatedBy = ?,
            UpdateDate = ?,
            UpdatedBy = ?
        WHERE UniqueCodeItem = ?
            AND UpdateDate < ?
        """

        # Run & commit statement
        cursor.executemany(update_sql, data_tuples_update)
        conn.commit()

    except sqlite3.Error as e:
        print("Error while updating data: ", e)
        conn.rollback()

    # Close the connection to the database
    conn.close()



def select_all_from(table_name:str):
    # Connect to SQLite database
    conn = sqlite3.connect('catalogue_Tara.db')
    cursor = conn.cursor()


    cursor.execute(f"SELECT * FROM {table_name}")
    for row in cursor.fetchall():
        print(row)

    # Commit changes and close connection
    conn.commit()
    conn.close()

