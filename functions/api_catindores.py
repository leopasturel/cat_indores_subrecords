import requests
import re
from xml.sax.saxutils import escape




def get_uuid_by_title(title: str, server: str = "https://cat.indores.fr/geonetwork",
                       username: str = None, password: str = None, exact: bool = True) -> list:
    """
    Search a GeoNetwork catalog by title and return matching UUID(s).

    Input:
        title (str): the title to search for
        server (str): the GeoNetwork server URL (default: "https://cat.indores.fr/geonetwork")
        username (str): optional, username for authentication
        password (str): optional, password for authentication
        exact (bool): whether to search for an exact match (default: True)

    Output:
        A list of dictionaries, each containing:
            - 'uuid': the UUID of the matching record
            - 'title': the title of the matching record
    """
    session = requests.Session()
    headers = {'Accept': 'application/json', 'Content-Type': 'application/json;charset=UTF-8'}

    if username and password:
        session.auth = (username, password)
        session.get(f'{server}/srv/api/me', headers=headers).raise_for_status()
        headers['X-XSRF-TOKEN'] = session.cookies.get('XSRF-TOKEN')

    field = 'resourceTitleObject.default.keyword' if exact else 'resourceTitleObject.default'
    query = {'term': {field: title}} if exact else {'query_string': {'query': f'+{field}:("{title}")'}}

    response = session.post(
        f'{server}/srv/api/search/records/_search',
        json={'query': query, 'size': 10, '_source': {'includes': ['resourceTitleObject.default']}},
        headers=headers,
    )
    response.raise_for_status()

    # Returns all the occurences found containing the title or title extract
    return [
        {'uuid': hit['_id'], 'title': hit['_source']['resourceTitleObject']['default']}
        for hit in response.json()['hits']['hits']
    ]



def get_record_by_uuid(uuid: str, server: str = "https://cat.indores.fr/geonetwork",
                        username: str = None, password: str = None,
                        output_format: str = 'json'):
    """
    Fetch the full content of a GeoNetwork record from its UUID.
    Can return the record as JSON (GeoNetwork converts the metadata on the fly)
    or as raw XML.

    Input:
        uuid (str): the UUID of the record to fetch
        server (str): the GeoNetwork server URL (default: "https://cat.indores.fr/geonetwork")
        username (str): optional, username for authentication
        password (str): optional, password for authentication
        output_format (str): 'json' or 'xml' (default: 'json')

    Output:
        dict if output_format='json', str (raw XML) if output_format='xml'.
    """
    if output_format not in ('json', 'xml'):
        raise ValueError("output_format must be 'json' or 'xml'")

    accept_header = 'application/json' if output_format == 'json' else 'application/xml'

    session = requests.Session()

    # authenticate if credentials are provided (required for private records)
    # /srv/api/me always returns JSON, so use a dedicated Accept header for it
    if username and password:
        session.auth = (username, password)
        session.get(f'{server}/srv/api/me', headers={'Accept': 'application/json'}).raise_for_status()
        xsrf_token = session.cookies.get('XSRF-TOKEN')
    else:
        xsrf_token = None

    # headers for the actual record request, using the requested format
    headers = {'Accept': accept_header}
    if xsrf_token:
        headers['X-XSRF-TOKEN'] = xsrf_token

    # main endpoint returning the record itself
    response = session.get(f'{server}/srv/api/records/{uuid}', headers=headers)
    response.raise_for_status()

    if output_format == 'json':
        return response.json()
    return response.text


# def get_record_by_uuid(uuid: str, server: str = "https://cat.indores.fr/geonetwork",
#                         username: str = None, password: str = None) -> dict:
#     """
#     Fetch the full content of a GeoNetwork record from its UUID.
#     Returns the record as JSON (GeoNetwork converts the metadata on the fly).

#     Input:
#         uuid (str): the UUID of the record to fetch
#         server (str): the GeoNetwork server URL (default: "https://cat.indores.fr/geonetwork")
#         username (str): optional, username for authentication
#         password (str): optional, password for authentication

#     Output:
#         dict: dictionary containing the record's metadata in JSON format.
#     """
#     session = requests.Session()
#     headers = {'Accept': 'application/json'}

#     # authenticate if credentials are provided (required for private records)
#     if username and password:
#         session.auth = (username, password)
#         session.get(f'{server}/srv/api/me', headers=headers).raise_for_status()
#         headers['X-XSRF-TOKEN'] = session.cookies.get('XSRF-TOKEN')

#     # main endpoint returning the record itself
#     response = session.get(f'{server}/srv/api/records/{uuid}', headers=headers)
#     response.raise_for_status()

#     return response.json()



def insert_record(xml_path: str, group: str = '138', server: str = "https://cat.indores.fr/geonetwork",
                   username: str = None, password: str = None, uuid_processing: str = 'GENERATEUUID') -> tuple[str, dict]:
    """
    Insert a new metadata record into the catalog from an XML file.

    Input:
        xml_path (str): path to the local XML file containing the metadata record to add
        group (str): id of the group the record will belong to (mandatory, check /srv/api/groups to list available groups)
                    Groups could be part of : 138 for GO-SEE, 139 for Tara Oceans, 140 for Tara Pacific.
        server (str): the GeoNetwork server URL (default: "https://cat.indores.fr/geonetwork")
        username (str): optional, username for authentication
        password (str): optional, password for authentication
        uuid_processing (str): how to handle the UUID already present in the XML.
            'NOTHING'       -> use the UUID from the XML, fails if it already exists
            'OVERWRITE'     -> replace the existing record sharing the same UUID
            'GENERATEUUID'  -> ignore the XML's UUID and generate a new one

    Output:
        str: the UUID of the newly inserted record (or None if insertion failed)
        dict: the JSON report from GeoNetwork (contains the new record's UUID)

    
    Example:
    uuid, report = insert_record(
        xml_path='xml_output/output_tara_oceans_leg_tara_20090913z.xml',
        group='138',  # group id, 138 for GO-SEE, 139 for Tara Oceans, 140 for Tara Pacific
        username=username_geonetwork,
        password=password_geonetwork,
    )
    print('Insert report:', report)
    """

    # First, check if the record already exists by title, to avoid duplicates
    with open(xml_path, 'r', encoding='utf-8') as f:
        xml_content = f.read()
        title_match = re.search(r'<gmd:title>.*?<gco:CharacterString>(.*?)</gco:CharacterString>.*?</gmd:title>', xml_content, re.DOTALL)
        if title_match:
            title = title_match.group(1)
            existing_records = get_uuid_by_title(title, username=username, password=password, exact=True)
            if existing_records:
                print(f"Record with title '{title}' already exists with UUID(s): {[r['uuid'] for r in existing_records]}")
                return None, None


    session = requests.Session()
    headers = {'Accept': 'application/json'}

    # authenticate to get the XSRF token (required for write operations)
    session.auth = (username, password)
    session.get(f'{server}/srv/api/me', headers=headers).raise_for_status()
    headers['X-XSRF-TOKEN'] = session.cookies.get('XSRF-TOKEN')

    params = {
        'metadataType': 'METADATA',
        'uuidProcessing': uuid_processing,
        'group': group,
        'publishToAll': 'true',
        'transformWith': '_none_',
    }

    with open(xml_path, 'rb') as f:
        files = {'file': (xml_path, f, 'application/xml')}
        response = session.post(
            f'{server}/srv/api/records',
            params=params,
            files=files,
            headers=headers,
        )

    if not response.ok:
        print('Server response:', response.status_code, response.text)
    response.raise_for_status()

    # Retrieve the generated UUID from the response JSON
    metadata_infos = response.json().get('metadataInfos', {})
    for entries in metadata_infos.values():
        if entries:
            generated_uuid = entries[0]['uuid']

    print(f"Inserted new record with UUID: {generated_uuid}")
    return generated_uuid, response.json()



def update_record(uuid, edits_dict, server = "https://cat.indores.fr/geonetwork",
                     username = None, password = None) -> dict:
    """
    Replace the abstract of a record using the XPath batch-editing endpoint.

    Input:
        uuid (str): the UUID of the record to update
        edits_dict (dict): a dictionary where keys are XPath expressions and values are the new text to set
        server (str): the GeoNetwork server URL (default: "https://cat.indores.fr/geonetwork")
        username (str): optional, username for authentication
        password (str): optional, password for authentication

    Output:
        dict: the JSON response from the GeoNetwork server after the update operation
    

    Example :
    uuid = '74012a82-16c4-4044-b531-796170132eee'
    edits_dict = {
        '/gmd:identificationInfo/gmd:MD_DataIdentification/gmd:abstract/gco:CharacterString':
            'This is the new abstract text.',
        '/gmd:identificationInfo/gmd:MD_DataIdentification/gmd:citation/gmd:CI_Citation/gmd:title/gco:CharacterString':
            'This is the new title.',
    }
 
    result = update_record(
        uuid,
        edits_dict,
        username=username_geonetwork,
        password=password_geonetwork,
    )
    print('Update result:', result)

    """
    session = requests.Session()
    headers = {'Accept': 'application/json', 'Content-Type': 'application/json;charset=UTF-8'}
 
    # authenticate to get the XSRF token (required for write operations)
    session.auth = (username, password)
    session.get(f'{server}/srv/api/me', headers=headers).raise_for_status()
    headers['X-XSRF-TOKEN'] = session.cookies.get('XSRF-TOKEN')
 
    # one edit entry per xpath, all sent together in the same request
    edits = [
        {'xpath': xpath, 'value': f'<gn_replace>{escape(new_text)}</gn_replace>'}
        for xpath, new_text in edits_dict.items()
    ]

 
    response = session.put(
        f'{server}/srv/api/records/batchediting',
        params={'uuids': uuid, 'updateDateStamp': 'true'},
        json=edits,
        headers=headers,
    )

    if not response.ok:
        # print the server's actual error message, much more informative
        # than the generic HTTPError raised by raise_for_status()
        print('Server response:', response.status_code, response.text)
    response.raise_for_status()
 
    return response.json()
 