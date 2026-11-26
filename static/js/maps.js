let mapsKey = "";
let scriptPromise = null;

function loadScript(src) {
  if (scriptPromise) return scriptPromise;
  scriptPromise = new Promise((resolve, reject) => {
    const el = document.createElement("script");
    el.src = src;
    el.async = true;
    el.onload = resolve;
    el.onerror = reject;
    document.head.appendChild(el);
  });
  return scriptPromise;
}

export async function prepareMaps(key) {
  mapsKey = key || mapsKey;
  if (mapsKey && !window.google?.maps) {
    try {
      await loadScript(
        `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(mapsKey)}&v=weekly`
      );
    } catch {
      mapsKey = "";
    }
  }
}

export function gpsPosition() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("GPS"));
      return;
    }
    const ok = (pos) =>
      resolve({
        lat: pos.coords.latitude,
        lng: pos.coords.longitude,
        accuracy: pos.coords.accuracy,
        source: "gps",
      });
    navigator.geolocation.getCurrentPosition(ok, () => {
      navigator.geolocation.getCurrentPosition(ok, reject, {
        enableHighAccuracy: false,
        timeout: 15000,
        maximumAge: 0,
      });
    }, {
      enableHighAccuracy: true,
      timeout: 12000,
      maximumAge: 0,
    });
  });
}

async function ipPosition() {
  const reads = [
    async () => {
      const res = await fetch("https://api.bigdatacloud.net/data/reverse-geocode-client?localityLanguage=en");
      const data = await res.json();
      const lat = Number(data.latitude);
      const lng = Number(data.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
      return { lat, lng, accuracy: 25000, source: "ip" };
    },
    async () => {
      const res = await fetch("https://ipwho.is/");
      const data = await res.json();
      const lat = Number(data.latitude);
      const lng = Number(data.longitude);
      if (!data.success || !Number.isFinite(lat) || !Number.isFinite(lng)) return null;
      return { lat, lng, accuracy: 30000, source: "ip" };
    },
  ];
  for (const read of reads) {
    try {
      const pos = await read();
      if (pos) return pos;
    } catch {
      /* next */
    }
  }
  return null;
}

export async function devicePosition() {
  try {
    return await gpsPosition();
  } catch {
    return ipPosition();
  }
}

export async function reverseGeocode(lat, lng) {
  if (mapsKey) {
    try {
      const res = await fetch(
        `https://maps.googleapis.com/maps/api/geocode/json?latlng=${lat},${lng}&key=${encodeURIComponent(mapsKey)}`
      );
      const data = await res.json();
      const first = data.results?.[0];
      if (first) {
        const parts = {};
        for (const c of first.address_components || []) {
          for (const t of c.types) parts[t] = c.long_name;
        }
        return {
          address: first.formatted_address,
          district:
            parts.administrative_area_level_2 ||
            parts.administrative_area_level_3 ||
            parts.locality ||
            "",
          state: parts.administrative_area_level_1 || "",
        };
      }
    } catch {
      /* fall through */
    }
  }
  try {
    const res = await fetch(
      `https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${lat}&longitude=${lng}&localityLanguage=en`
    );
    const data = await res.json();
    return {
      address: [data.locality, data.city, data.principalSubdivision, data.countryName]
        .filter(Boolean)
        .join(", "),
      district: data.city || data.locality || data.localityInfo?.administrative?.[2]?.name || "",
      state: data.principalSubdivision || "",
    };
  } catch {
    return { address: `${lat.toFixed(5)}, ${lng.toFixed(5)}`, district: "", state: "" };
  }
}

const MAP_STYLE = [
  { featureType: "poi", stylers: [{ visibility: "off" }] },
  { featureType: "transit", stylers: [{ visibility: "simplified" }] },
  { elementType: "labels.icon", stylers: [{ visibility: "off" }] },
];

function googleTiles(map) {
  return L.tileLayer("https://mt{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}", {
    maxZoom: 21,
    minZoom: 2,
    subdomains: ["0", "1", "2", "3"],
    attribution: "Google",
  }).addTo(map);
}

function addLocateButton(el, go, googleMap) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "map-locate";
  btn.textContent = "GPS";
  btn.onclick = (e) => {
    e.preventDefault();
    go();
  };
  if (googleMap && window.google?.maps) {
    googleMap.controls[window.google.maps.ControlPosition.RIGHT_BOTTOM].push(btn);
    return;
  }
  el.querySelector(".map-locate")?.remove();
  el.style.position = el.style.position || "relative";
  el.appendChild(btn);
}

export function renderMap(el, { center, markers = [], zoom = 16, me = null } = {}) {
  if (!el) return null;
  const lat = Number(center?.[0]);
  const lng = Number(center?.[1]);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;

  if (window.google?.maps) {
    const map = new window.google.maps.Map(el, {
      center: { lat, lng },
      zoom,
      mapTypeControl: false,
      streetViewControl: false,
      fullscreenControl: true,
      zoomControl: true,
      clickableIcons: false,
      gestureHandling: "greedy",
      styles: MAP_STYLE,
    });
    const pins = [];
    for (const m of markers) {
      const pin = new window.google.maps.Marker({
        position: { lat: Number(m.lat), lng: Number(m.lng) },
        map,
        title: m.title || "",
        icon: m.me
          ? {
              path: window.google.maps.SymbolPath.CIRCLE,
              scale: 10,
              fillColor: "#FF5A3D",
              fillOpacity: 1,
              strokeColor: "#ffffff",
              strokeWeight: 3,
            }
          : undefined,
      });
      if (m.title) {
        const info = new window.google.maps.InfoWindow({ content: m.title });
        pin.addListener("click", () => info.open({ map, anchor: pin }));
      }
      pins.push(pin);
    }
    const extras = markers.filter((m) => !m.me);
    if (extras.length > 1) {
      const bounds = new window.google.maps.LatLngBounds();
      extras.forEach((m) => bounds.extend({ lat: Number(m.lat), lng: Number(m.lng) }));
      map.fitBounds(bounds, 56);
    }
    const api = {
      panTo(a, b) {
        map.panTo({ lat: a, lng: b });
        map.setZoom(17);
      },
      invalidate() {
        window.google.maps.event.trigger(map, "resize");
        map.setCenter({ lat, lng });
      },
      remove() {},
    };
    addLocateButton(
      el,
      async () => {
        const here = await devicePosition();
        if (here) api.panTo(here.lat, here.lng);
      },
      map
    );
    return api;
  }

  if (el._nsLeaflet) {
    el._nsLeaflet.remove();
    el._nsLeaflet = null;
  }
  const map = L.map(el, { zoomControl: true, attributionControl: false }).setView([lat, lng], zoom);
  googleTiles(map);
  const layer = [];
  for (const m of markers) {
    const icon = m.me
      ? L.divIcon({ className: "me-pin", html: '<span class="me-dot"></span>', iconSize: [18, 18] })
      : undefined;
    layer.push(L.marker([m.lat, m.lng], icon ? { icon } : {}).addTo(map).bindPopup(m.title || ""));
  }
  const extras = markers.filter((m) => !m.me);
  if (extras.length > 1) {
    map.fitBounds(L.featureGroup(layer.filter((_, i) => !markers[i].me)).getBounds().pad(0.18));
  }
  el._nsLeaflet = map;
  setTimeout(() => map.invalidateSize(), 180);
  const api = {
    panTo(a, b) {
      map.setView([a, b], 17);
    },
    invalidate() {
      map.invalidateSize();
    },
    remove() {
      map.remove();
      el._nsLeaflet = null;
    },
  };
  addLocateButton(el, async () => {
    const here = await devicePosition();
    if (here) api.panTo(here.lat, here.lng);
  });
  return api;
}

export async function mapAtUserOr(el, fallbackMarkers = [], zoom = 16) {
  let here = null;
  try {
    here = await gpsPosition();
  } catch {
    here = null;
  }
  if (!here) {
    try {
      here = await ipPosition();
    } catch {
      here = null;
    }
  }
  if (!here) return null;
  const nearby = fallbackMarkers.filter((m) => {
    const dlat = Number(m.lat) - here.lat;
    const dlng = Number(m.lng) - here.lng;
    return Number.isFinite(dlat) && Number.isFinite(dlng) && Math.hypot(dlat, dlng) < 0.35;
  });
  const markers = nearby.map((m) => ({ ...m, me: false }));
  markers.unshift({ lat: here.lat, lng: here.lng, title: here.source === "ip" ? "Near you" : "GPS", me: true });
  return renderMap(el, {
    center: [here.lat, here.lng],
    markers,
    zoom: here.source === "ip" ? Math.min(zoom, 12) : zoom,
    me: here,
  });
}
