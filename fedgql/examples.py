"""Hand-written few-shot examples. Example sets come from a DIFFERENT graph than the one
being queried (ride-hailing examples for everything except ride-hailing; video examples for ride-hailing)."""

RIDE_HAILING = [
    ("Pull the member for user-007: phone of record, and for its rider (gross rides and home address; "
     "for each of its rides (distance kilometres and workflow state)). Alongside that, for that same key, "
     "pull remittance methods for user user-007 — for each, default-designation flag and last four.",
     '''{
  user(userId: "user-007") {
    phone
    rider {
      totalRides
      homeAddress
      rides {
        distanceKm
        status
      }
    }
  }
  paymentMethods(userId: "user-007") {
    isDefault
    lastFour
  }
}'''),
    ("Driver ops needs: pull nearby drivers with lat 40.7, with lng -74.0, with radius kilometres 3 — "
     "for each, aggregate journeys and acceptance rate, and for its current location (most recent last revised and heading).",
     '''{
  nearbyDrivers(lat: 40.7, lng: -74.0, radiusKm: 3) {
    totalTrips
    acceptanceRate
    currentLocation {
      lastUpdated
      heading
    }
  }
}'''),
    ("Give me the ETA estimate for operator driver-003 with pickup lat 40.7, with pickup lng -74.0: distance kilometres "
     "and surge multiplier. In the same request, for that same key, pull the earnings summary for driver driver-003 "
     "from 2024-01-01T00:00:00Z to 2024-01-31T23:59:59Z: net payout and aggregate trips.",
     '''{
  estimateEta(driverId: "driver-003", pickupLat: 40.7, pickupLng: -74.0) {
    distanceKm
    surgeMultiplier
  }
  driverEarnings(driverId: "driver-003", from: "2024-01-01T00:00:00Z", to: "2024-01-31T23:59:59Z") {
    netPayout
    totalTrips
  }
}'''),
]

VIDEO = [
    ("Show me the title content-005: headline and release year, and for each of its genres (name), "
     "and for its cast capped at the top 5 (role name and role type; for its person (name)).",
     '''{
  content(id: "content-005") {
    title
    releaseYear
    genres {
      name
    }
    cast(limit: 5) {
      roleName
      roleType
      person {
        name
      }
    }
  }
}'''),
    ("Surface the remittance payment-002: dollar figure and currency, and for its member "
     "(for its current subscription (whether it is active; for its tier (tier name))).",
     '''{
  payment(id: "payment-002") {
    amount
    currency
    user {
      currentSubscription {
        isActive
        plan {
          planName
        }
      }
    }
  }
}'''),
    ("Get trending titles for region US capped at the top 3 \u2014 for each, headline and mean rating. "
     "In the same request, for that same key, pull the watch progress for profile profile-004 with content content-005 \u2014 "
     "elapsed seconds.",
     '''{
  trending(region: "US", limit: 3) {
    title
    avgRating
  }
  watchProgress(profileId: "profile-004", contentId: "content-005") {
    progressSecs
  }
}'''),
]

EXAMPLE_GRAPH = {"ride-hailing": ("ride-hailing", RIDE_HAILING),
                 "video": ("video", VIDEO)}


def pick(target_db: str):
    """Return (example_db, examples) from a graph different from target_db."""
    import os
    key = "video" if target_db == "ride-hailing" else "ride-hailing"
    return (EXAMPLE_GRAPH_PLAIN if os.environ.get("PROMPT_STYLE") == "plain" else EXAMPLE_GRAPH)[key]


# ---- plain-wording variants (PROMPT_STYLE=plain): same queries, questions use real schema names ----
RIDE_HAILING_PLAIN = [
    ("Get the user user-007: phone, and for its rider (total rides and home address; "
     "for each of its rides (distance km and status)). In the same request, for that same key, "
     "get payment methods for user user-007 \u2014 for each, is default and last four.", RIDE_HAILING[0][1]),
    ("Get nearby drivers with lat 40.7, with lng -74.0, with radius km 3 \u2014 "
     "for each, total trips and acceptance rate, and for its current location (last updated and heading).", RIDE_HAILING[1][1]),
    ("Get the estimate eta for driver driver-003 with pickup lat 40.7, with pickup lng -74.0: distance km "
     "and surge multiplier. In the same request, for that same key, get the driver earnings for driver driver-003 "
     "from 2024-01-01T00:00:00Z to 2024-01-31T23:59:59Z: net payout and total trips.", RIDE_HAILING[2][1]),
]
VIDEO_PLAIN = [
    ("Get the content content-005: title and release year, and for each of its genres (name), "
     "and for its cast limited to 5 (role name and role type; for its person (name)).", VIDEO[0][1]),
    ("Get the payment payment-002: amount and currency, and for its user "
     "(for its current subscription (is active; for its plan (plan name))).", VIDEO[1][1]),
    ("Get trending for region US limited to 3 \u2014 for each, title and avg rating. "
     "In the same request, for that same key, get the watch progress for profile profile-004 with content content-005 \u2014 "
     "progress secs.", VIDEO[2][1]),
]
EXAMPLE_GRAPH_PLAIN = {"ride-hailing": ("ride-hailing", RIDE_HAILING_PLAIN),
                       "video": ("video", VIDEO_PLAIN)}
