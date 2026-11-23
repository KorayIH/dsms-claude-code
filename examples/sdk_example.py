"""Using the DSMS Python SDK (dsms-sdk) in scripts or notebooks, with the token loaded from the credentials file.

The script loads the credentials file at run time inside its own process, the token is not in the code. The SDK
keeps it as a pydantic SecretStr, so printing the config shows '**********'.

Limits (see the README): this is not the protection of the MCP server. With the sandbox and denyRead on ~/.dsms
the script cannot read the file when Claude runs it, so run it yourself. Without the sandbox the script runs as
your user, and code that Claude writes could print the token with get_secret_value().

    pip install dsms-sdk
    python examples/sdk_example.py
"""
from pathlib import Path

from dsms import DSMS

ENV = Path.home() / ".dsms" / "dsms.env"   # DSMS_HOST_URL and DSMS_TOKEN, see dsms.env.example

dsms = DSMS(env=str(ENV))                  # loads the file into this process only

rows = dsms.sparql_interface.query("""
    SELECT ?class (COUNT(?s) AS ?n) WHERE { ?s a ?class }
    GROUP BY ?class ORDER BY DESC(?n) LIMIT 10
""")
for b in rows["results"]["bindings"]:
    print(b["class"]["value"], b["n"]["value"])
