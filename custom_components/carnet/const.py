"""Constants of the Carnet integration."""

from datetime import timedelta

DOMAIN = "carnet"

# Carnet's backend. The key is public, as in the web app: what protects the data is the token.
DEFAULT_URL = "https://jsbmjwkddomialsrnmta.supabase.co"
DEFAULT_KEY = "sb_publishable_369z6QckpGZvTd61J55_Og_BzQROx_D"

CONF_KEY = "key"

# The car uploads every 5 minutes while it is on, so asking more often shows nothing new.
SCAN_INTERVAL = timedelta(minutes=5)

EVENT_TRIP_ENDED = f"{DOMAIN}_trip_ended"
