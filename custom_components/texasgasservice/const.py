"""Constants for the Texas Gas Service integration."""

DOMAIN = "texasgasservice"

CONF_TOKEN = "token"
CONF_BILLING_ACCOUNT_NUMBER = "billing_account_number"

# Shared ONE Gas customer portal backend (Texas Gas Service is a ONE Gas
# subsidiary; Kansas Gas Service / Oklahoma Natural Gas share the same app).
#
# This is the app's "legacyApiUrl", not its versioned "apiUrl" (which lives
# on the ldcapi subdomain under /v1/). The app's request interceptor
# (resolveUrl()) only routes a call to the versioned apiUrl when the request
# carries an explicit version context; getAccountSummary and
# getAccountUsageTableHistory (-> getusagehistoryextended) are called via a
# plain this.http.post() with no such context, so they resolve here instead.
# Confirmed live: POSTing here without a token returns 400 "Missing
# Authorization-Token" (route exists), whereas the versioned /v1/ URL 404s.
BASE_URL = "https://api.texasgasservice.com/api/"
PORTAL_ROOT_URL = "https://www.texasgasservice.com/"

# The header the portal's own app reads/writes for its session token.
# Confirmed from the portal's own JS: every response can carry a refreshed
# token here, and the client is expected to use it on the next request
# (sliding session) instead of re-authenticating.
TOKEN_HEADER = "Authorization-Token"

# Every API response carries a refreshed Authorization-Token, but each one
# hard-expires ~40 minutes after issue (a 20-minute ExpireTime claim plus a
# 20-minute grace period), so the sliding session only survives while polls
# keep landing inside that window — a gap of 40+ minutes without a
# successful poll (HA restarts, portal hiccups) forces a fresh token from a
# real browser login (see config flow). Poll every 5 minutes so a normal
# HA update cadence leaves several missed polls of margin.
UPDATE_INTERVAL_MINUTES = 5

DEFAULT_MONTHS_OF_HISTORY = 13

# Retry transient failures (timeouts, connection errors, 429/5xx) a couple of
# times with linear backoff before giving up and letting the coordinator's
# own UpdateFailed/next-poll cycle take over. Auth failures (401/403) and
# other 4xx client errors are never retried here.
RETRY_MAX_ATTEMPTS = 3
RETRY_BACKOFF_BASE_SECONDS = 1.0
RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}

# The portal's own HTTP interceptor (w5.createRequestObject in the JS)
# merges these into the JSON body of *every* POST request app-wide:
#   {auditInfo: {..., ldcProvider}, company: ldcProvider, culture, ldcProvider, ...body}
# "TGS" is this.ldcService.currentLdc.id for the texasgasservice.com hostname
# (var Ba = {kgs:"KGS", ong:"ONG", tgs:"TGS"}). Without these, the backend
# apparently can't scope the account lookup to Texas Gas Service: requests
# authenticate fine but getaccountsummary returns a null body.
LDC_PROVIDER = "TGS"
CULTURE = "en-US"
