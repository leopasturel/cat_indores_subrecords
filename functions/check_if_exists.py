def check_if_exists(df, value, column_name):
    """
    Check if a given entry already exists in the DataFrame based on a specific column.
    Input:
        df: DataFrame to check for the existence of the entry
        value: The value to check for in the DataFrame
        column_name: The column name containing the values

    Output:
        index: The index of the entry if it exists, or the next available index if it does not exist
        new_entry: Boolean indicating whether the entry is new (True) or already exists (False)

    Example of use:
    index, new_entry = check_if_exists(df = df_target_main, value = unique_code_sheet, column_name = 'UniqueCodeSheet')
    """
    if value in df[column_name].values:
        new_entry = False
        index = df.index[df[column_name] == value][0]
    else:
        new_entry = True
        index = len(df)

    return index, new_entry