GET_JOB_BY_ID_QUERY = """
SELECT * FROM mh_jobs WHERE id = %s LIMIT 1
"""
