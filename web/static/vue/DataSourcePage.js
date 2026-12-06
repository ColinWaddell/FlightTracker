/**
 * Data Source page - lookup priority, per-provider configuration, and
 * weather data.
 *
 * The two priority lists are reordered by dragging the grip handle on
 * each row (native HTML5 drag & drop; the handle is also a button, so
 * ArrowUp/ArrowDown reorder via keyboard).  The final order and enabled
 * flags are serialised into hidden <input> elements as JSON so the form
 * submits like any other page.
 *
 * The per-provider config cards are generated from the backend's field
 * descriptors (FT_PAGE_DATA.providersMeta), so adding a field to a
 * provider's ProviderConfig is all that's needed for it to appear here.
 * Sensitive fields arrive pre-masked by the backend and use mask-token
 * semantics: submitting the mask keeps the stored secret, clearing the
 * field clears the secret.
 */

import { defineComponent, computed, reactive, ref } from "./vendor.js";

import ImageUploadCard from "./ImageUploadCard.js";

export default defineComponent({
  name: "DataSourcePage",
  components: { ImageUploadCard },
  props: {
    store: { type: Object, required: true },
  },
  setup(props) {
    // --- Drag & drop reordering -------------------------------------------
    // Rows are only draggable while their grip handle is held down, so the
    // rest of the row (checkbox, label) keeps normal click/select behaviour.
    const armedKey = ref(null);
    const dragState = reactive({ listId: null, from: -1, over: -1 });

    // Provider settings cards, alphabetically by display name
    // (the backend sends them in catalogue order).
    const sortedProvidersMeta = computed(() =>
      [...props.store.ui.providersMeta].sort((a, b) =>
        a.name.localeCompare(b.name, undefined, { sensitivity: "base" })
      )
    );

    function armDrag(key) {
      armedKey.value = key;
    }

    function disarmDrag() {
      armedKey.value = null;
    }

    function listById(listId) {
      return listId === "flight"
        ? props.store.flightProvidersOrder
        : props.store.routeProvidersOrder;
    }

    function onDragStart(listId, index, event) {
      dragState.listId = listId;
      dragState.from = index;
      dragState.over = index;
      event.dataTransfer.effectAllowed = "move";
      // Required for Firefox to initiate the drag.
      event.dataTransfer.setData("text/plain", String(index));
    }

    function onDragOver(listId, index, event) {
      if (dragState.listId !== listId) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
      dragState.over = index;
    }

    function onDrop(listId, index, event) {
      event.preventDefault();
      if (dragState.listId === listId && dragState.from >= 0 && dragState.from !== index) {
        const list = listById(listId);
        const entry = list.splice(dragState.from, 1)[0];
        list.splice(index, 0, entry);
      }
      onDragEnd();
    }

    function onDragEnd() {
      dragState.listId = null;
      dragState.from = -1;
      dragState.over = -1;
      disarmDrag();
    }

    function isDragging(listId, index) {
      return dragState.listId === listId && dragState.from === index;
    }

    function isDragOver(listId, index) {
      return dragState.listId === listId && dragState.over === index && dragState.from !== index;
    }

    // Keyboard fallback on the grip handle (it is a real <button>).
    function moveList(list, index, delta) {
      const target = index + delta;
      if (target < 0 || target >= list.length) return;
      const entry = list.splice(index, 1)[0];
      list.splice(target, 0, entry);
    }

    function providerName(list, pid) {
      const meta = props.store.ui.providersMeta.find((p) => p.id === pid);
      return meta ? meta.name : pid;
    }

    function settingsFor(pid) {
      const providers = props.store.config.providers;
      if (!providers[pid]) providers[pid] = {};
      return providers[pid];
    }

    // Rate-limit fields (api_limiting_enabled / api_limit) ride every
    // provider's descriptor.  They only matter while the global mode is
    // daily/monthly: with "none" both controls are hidden, and the
    // max-calls input is additionally gated on the provider's own
    // checkbox.  Flight providers also carry a polling_rate field
    // (generated rows below), whose descriptor default is the provider's
    // shipped rate and backs its "Default (Ns)" restore button.
    // (The keys are named here; the renderer below stays
    // descriptor-driven for everything else.)
    function rateLimitActive() {
      return props.store.config.api_limit_mode !== "none";
    }

    function providerRateLimitOn(pid) {
      return !!settingsFor(pid).api_limiting_enabled;
    }

    // Polling-rate row: "Default (Ns)" restores the provider's shipped
    // rate from its descriptor; the value only persists when the form is
    // saved, like every other field.
    function isDefault(pid, field) {
      return Number(settingsFor(pid)[field.key]) === Number(field.default);
    }

    function restoreDefault(pid, field) {
      settingsFor(pid)[field.key] = field.default;
    }

    // The max-calls label mirrors the global mode ("Max daily API calls"
    // / "Max monthly API calls"); every other field keeps its
    // descriptor label untouched.
    function fieldLabel(meta, field) {
      if (field.key === "api_limit") {
        const mode = props.store.config.api_limit_mode;
        if (mode === "daily") return "Max daily API calls";
        if (mode === "monthly") return "Max monthly API calls";
      }
      return field.label;
    }

    function visibleFields(meta) {
      return meta.fields.filter((field) => {
        if (field.key === "api_limiting_enabled") return rateLimitActive();
        if (field.key === "api_limit") {
          return rateLimitActive() && providerRateLimitOn(meta.id);
        }
        return true;
      });
    }

    function providersJson(list) {
      return JSON.stringify(list.map((e) => ({ provider: e.provider, enabled: !!e.enabled })));
    }

    // A provider is enabled if its checkbox is ticked in either lookup
    // priority list above; both lists are reactive so the badge in each
    // provider's settings card updates live.
    function inAnyList(pid) {
      return (
        props.store.flightProvidersOrder.some((e) => e.provider === pid) ||
        props.store.routeProvidersOrder.some((e) => e.provider === pid)
      );
    }

    function providerEnabled(pid) {
      return (
        props.store.flightProvidersOrder.some((e) => e.provider === pid && e.enabled) ||
        props.store.routeProvidersOrder.some((e) => e.provider === pid && e.enabled)
      );
    }

    function anyFlightProviderEnabled() {
      return props.store.flightProvidersOrder.some((e) => e.enabled);
    }

    return {
      sortedProvidersMeta,
      armedKey,
      armDrag,
      disarmDrag,
      onDragStart,
      onDragOver,
      onDrop,
      onDragEnd,
      isDragging,
      isDragOver,
      moveList,
      providerName,
      settingsFor,
      isDefault,
      restoreDefault,
      visibleFields,
      fieldLabel,
      rateLimitActive,
      providersJson,
      inAnyList,
      providerEnabled,
      anyFlightProviderEnabled,
    };
  },
  template: `
    <div>
    <h2 class="fs-4 fw-semibold mb-3"><i class="bi bi-hdd-network me-2"></i>Data Source</h2>

    <!-- ====== Lookup Priority ====== -->
    <div id="group-lookup-priority" class="card mb-3 p-3">
      <p class="section-heading"><i class="bi bi-sort-numeric-down me-2"></i>Data Manager</p>

      <!-- Flight and route providers side by side (stacked on smaller screens) -->
      <div class="row g-3">
        <div class="col-12 col-lg-6">
          <h5>Aircraft monitoring<i class="bi bi-radar text-black-50 ms-2"></i></h5>
          <ul class="list-group mb-1">
            <li v-for="(entry, index) in store.flightProvidersOrder" :key="entry.provider"
                class="list-group-item d-flex align-items-center gap-2 py-2"
                :class="{ 'ft-dragging': isDragging('flight', index), 'ft-drag-over': isDragOver('flight', index) }"
                :draggable="armedKey === 'flight-' + entry.provider"
                @dragstart="onDragStart('flight', index, $event)"
                @dragover="onDragOver('flight', index, $event)"
                @drop="onDrop('flight', index, $event)"
                @dragend="onDragEnd">
              <input type="checkbox" class="form-check-input mt-0" :id="'fp-enabled-' + entry.provider"
                     v-model="entry.enabled" />
              <label class="form-check-label flex-grow-1" :for="'fp-enabled-' + entry.provider"
                     :class="{ 'text-body-secondary': !entry.enabled }">
                {{ providerName(store.flightProvidersOrder, entry.provider) }}
              </label>
              <button type="button" class="btn btn-sm btn-outline-secondary ft-drag-handle"
                      :aria-label="'Reorder ' + entry.provider"
                      @mousedown="armDrag('flight-' + entry.provider)"
                      @keydown="armDrag('flight-' + entry.provider)"
                      @keydown.up.prevent="moveList(store.flightProvidersOrder, index, -1)"
                      @keydown.down.prevent="moveList(store.flightProvidersOrder, index, 1)"
                      @blur="disarmDrag">
                <i class="bi bi-grip-vertical"></i>
              </button>
            </li>
          </ul>
          <input type="hidden" name="flight_providers_json"
                 :value="providersJson(store.flightProvidersOrder)" />
        </div>

        <div class="col-12 col-lg-6">
          <h5>Routing and aircraft information<i class="bi bi-map text-black-50 ms-2"></i></h5>
          <ul class="list-group mb-2">
            <li v-for="(entry, index) in store.routeProvidersOrder" :key="entry.provider"
                class="list-group-item d-flex align-items-center gap-2 py-2"
                :class="{ 'ft-dragging': isDragging('route', index), 'ft-drag-over': isDragOver('route', index) }"
                :draggable="armedKey === 'route-' + entry.provider"
                @dragstart="onDragStart('route', index, $event)"
                @dragover="onDragOver('route', index, $event)"
                @drop="onDrop('route', index, $event)"
                @dragend="onDragEnd">
              <input type="checkbox" class="form-check-input mt-0" :id="'rp-enabled-' + entry.provider"
                     v-model="entry.enabled" />
              <label class="form-check-label flex-grow-1" :for="'rp-enabled-' + entry.provider"
                     :class="{ 'text-body-secondary': !entry.enabled }">
                {{ providerName(store.routeProvidersOrder, entry.provider) }}
              </label>
              <button type="button" class="btn btn-sm btn-outline-secondary ft-drag-handle"
                      :aria-label="'Reorder ' + entry.provider"
                      @mousedown="armDrag('route-' + entry.provider)"
                      @keydown="armDrag('route-' + entry.provider)"
                      @keydown.up.prevent="moveList(store.routeProvidersOrder, index, -1)"
                      @keydown.down.prevent="moveList(store.routeProvidersOrder, index, 1)"
                      @blur="disarmDrag">
                <i class="bi bi-grip-vertical"></i>
              </button>
            </li>
          </ul>
          <input type="hidden" name="route_providers_json"
                 :value="providersJson(store.routeProvidersOrder)" />
        </div>
      </div>

      <hr class="my-3" />
      <h5>API Rate Limiting</h5>
      <div class="mb-1">
        <label class="form-label small" for="api_limit_mode">Limit mode</label>
        <select class="form-select form-select-sm" id="api_limit_mode" name="api_limit_mode"
                v-model="store.config.api_limit_mode" style="max-width:14rem">
          <option value="none">None - no limiting</option>
          <option value="daily">Daily limit per provider</option>
          <option value="monthly">Monthly limit per provider</option>
        </select>
        <div class="form-text text-muted small">
            Each provider can have a maximum number of API calls configured within its settings.
        </div>
        <div v-if="rateLimitActive()" class="form-text text-warning small mt-1">
          <i class="bi bi-exclamation-triangle-fill me-1"></i>These limits are provided as a
          safeguard against excessive API usage, but are not guaranteed to prevent additional
          charges. You are responsible for monitoring your usage and any costs incurred by
          your API provider.
        </div>
      </div>

      <hr class="my-3" />
      <h5>Tracking Limit</h5>
      <div>
        <label class="form-label small" for="max_flight_lookup">Flights to track</label>
        <input type="number" class="form-control form-control-sm" id="max_flight_lookup"
               name="max_flight_lookup" v-model.number="store.config.max_flight_lookup"
               min="1" max="20" style="width:6rem" />
        <div class="form-text text-warning small mt-1" v-if="anyFlightProviderEnabled()">
          <i class="bi bi-exclamation-triangle-fill me-1"></i>Flights are sorted by closest first.
          Keep this low for online providers - each flight requires a separate API call and
          higher values risk hitting rate limits.
        </div>
      </div>
      <div class="mt-2">
        <label class="form-label small" for="max_flight_track_minutes">Max tracking time (minutes)</label>
        <input type="number" class="form-control form-control-sm" id="max_flight_track_minutes"
               name="max_flight_track_minutes" v-model.number="store.config.max_flight_track_minutes"
               min="0" max="1440" step="any" style="width:6rem" />
        <div class="form-text text-muted small">
          Drop a flight from the display once it has been tracked for this many minutes.
          Decimal values are allowed (<code>0.5</code> = 30 seconds).
          A value of <code>0</code> disables this feature.
        </div>
      </div>
    </div>

    <!-- ====== Provider Settings (generated from descriptors) ====== -->
    <div id="group-provider-config" class="mb-3">

      <h3 class="fs-4 fw-semibold my-3"><i class="bi bi-sliders me-2"></i>Provider Settings</h3>

      <table class="mb-3">
        <tr>
            <th colspan="2" class="text-muted ps-1">Provider capabilities</th>
        </tr>
        <tr>
            <td><span class="badge text-bg-light text-secondary">flights</span></td>
            <td>Live flight positions</td>
            <td><span class="badge text-bg-light text-secondary ms-3">aircraft</span></td>
            <td>Aircraft details</td>
        </tr>
        <tr>
            <td><span class="badge text-bg-light text-secondary">routes</span></td>
            <td>Origin/destination airports</td>
            <td><span class="badge text-bg-light text-secondary ms-3">squawk</span></td>
            <td>Squawk codes</td>
        </tr>
      </table>

      <div class="row g-3">
        <div v-for="meta in sortedProvidersMeta" :key="meta.id" class="col-12 col-lg-6">
          <div class="card h-100 d-flex flex-column">
            <div class="card-header">
              <h5 class="mb-0">{{ meta.name }}</h5>
            </div>
            <ul class="list-group list-group-flush">
              <li v-if="meta.description" class="list-group-item small text-muted" v-html="meta.description"></li>

              <template v-if="visibleFields(meta).length">
                <li v-for="field in visibleFields(meta)" :key="field.key" class="list-group-item">
                  <!-- Polling-rate row: number input flanked by a
                       "Default (Ns)" restore button driven by the
                       descriptor default.  type="button" keeps the
                       settings form from submitting on click. -->
                  <template v-if="field.key === 'polling_interval'">
                    <label class="form-label small mb-1" :for="'providers-' + meta.id + '-' + field.key">
                      {{ field.label }}
                      <span v-if="field.required" class="text-danger">*</span>
                    </label>
                    <div class="d-flex gap-2">
                      <input type="number" class="form-control form-control-sm"
                             :id="'providers-' + meta.id + '-' + field.key"
                             :name="'providers.' + meta.id + '.' + field.key"
                             v-model="settingsFor(meta.id)[field.key]"
                             min="1" max="300" step="1" style="max-width:7rem" />
                      <button type="button" class="btn btn-sm btn-outline-secondary flex-shrink-0"
                              :disabled="isDefault(meta.id, field)"
                              :title="'Restore the default ' + field.default + ' second rate'"
                              @click="restoreDefault(meta.id, field)">
                        <i class="bi bi-arrow-counterclockwise me-1"></i>Default ({{ field.default }}s)
                      </button>
                    </div>
                    <div class="form-text text-muted small mt-1">
                      Seconds between polls. The default for this provider is
                      {{ field.default }}s - recommended unless your source updates
                      faster (a local receiver like tar1090 can poll every second;
                      keep public feeds at 15s or more).
                    </div>
                  </template>
                  <template v-else>
                  <label v-if="field.type !== 'bool'" class="form-label small mb-1" :for="'providers-' + meta.id + '-' + field.key">
                    {{ fieldLabel(meta, field) }}
                    <span v-if="field.required" class="text-danger">*</span>
                  </label>

                  <input v-if="field.type === 'password'"
                         type="password" class="form-control form-control-sm"
                         :id="'providers-' + meta.id + '-' + field.key"
                         :name="'providers.' + meta.id + '.' + field.key"
                         v-model="settingsFor(meta.id)[field.key]"
                         :placeholder="field.description" autocomplete="new-password" />
                  <input v-else-if="field.type === 'int'"
                         type="number" class="form-control form-control-sm"
                         :id="'providers-' + meta.id + '-' + field.key"
                         :name="'providers.' + meta.id + '.' + field.key"
                         v-model="settingsFor(meta.id)[field.key]"
                         :placeholder="field.description" />
                  <div v-else-if="field.type === 'bool'" class="form-check">
                    <!-- Unchecked checkboxes post nothing: pair a hidden
                         "false" with the checkbox so the backend always
                         sees a value (the last posted value wins). -->
                    <input type="hidden"
                           :name="'providers.' + meta.id + '.' + field.key"
                           value="false" />
                    <!-- Bools are self-contained: checkbox + label on one
                         line, no description block below. -->
                    <input type="checkbox" class="form-check-input"
                           :id="'providers-' + meta.id + '-' + field.key"
                           :name="'providers.' + meta.id + '.' + field.key"
                           v-model="settingsFor(meta.id)[field.key]" />
                    <label class="form-check-label small" :for="'providers-' + meta.id + '-' + field.key">
                      {{ field.label }}
                      <span v-if="field.required" class="text-danger">*</span>
                    </label>
                  </div>
                  <input v-else
                         type="text" class="form-control form-control-sm"
                         :id="'providers-' + meta.id + '-' + field.key"
                         :name="'providers.' + meta.id + '.' + field.key"
                         v-model="settingsFor(meta.id)[field.key]"
                         :placeholder="field.description" autocomplete="off" />

                  <!-- Int fields (like passwords) put their description
                       inside the control as placeholder text instead of
                       a help line below it. -->
                  <div class="form-text text-muted small"
                       v-if="field.description && field.type !== 'password' && field.type !== 'int' && field.type !== 'bool'">
                    {{ field.description }}
                  </div>
                  </template>
                </li>
              </template>
              <li v-else-if="!meta.fields.length" class="list-group-item small fst-italic text-muted">
                This provider takes no configuration.
              </li>
            </ul>
            <div class="card-footer mt-auto">
              <span v-if="inAnyList(meta.id)" class="badge me-1"
                    :class="providerEnabled(meta.id) ? 'text-bg-success' : 'text-bg-dark text-light'">
                {{ providerEnabled(meta.id) ? 'enabled' : 'disabled' }}
              </span>
              <span v-if="meta.configured" class="badge me-1 text-bg-success">configured</span>
              <span v-else-if="meta.missing_required.length" class="badge me-1 text-bg-warning">
                missing {{ meta.missing_required.join(', ') }}
              </span>
              <span class="badge me-1 text-bg-light text-secondary">
                <template v-for="(term, ti) in [...meta.capabilities, ...meta.live_fields]" :key="term"
                ><span v-if="ti > 0"> / </span><span
                    :title="meta.live_fields.includes(term) ? 'Provided live by this feed - usable as {'+term+'} in the custom scroller' : undefined"
                  >{{ term }}</span></template>
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- ====== Weather Data ====== -->
    <div id="group-weather-data" class="card mb-3 p-3">
      <p class="section-heading"><i class="bi bi-cloud-sun me-2"></i>Weather Data</p>

      <h5>API Key</h5>
      <div class="mb-3">
        <label class="form-label small">WeatherAPI.com API Key</label>
        <input type="password" class="form-control form-control-sm"
               name="weatherapi_key" id="weatherapi_key"
               v-model="store.config.weatherapi_key"
               placeholder="Get a free key at weatherapi.com" />
        <div v-if="store.ui.weatherKeyError" class="form-text small" style="color:#dc3545">
          A WeatherAPI.com API key is required when weather is enabled.
        </div>
        <div class="form-text text-muted small">
          Weather uses your flight location coordinates.
          <a href="https://www.weatherapi.com/pricing.aspx" target="_blank">Get a free key here</a>.
        </div>
      </div>

      <hr class="my-3" />
      <h5>Refresh Interval</h5>
      <div class="mb-3">
        <label class="form-label small">Refresh interval (minutes)</label>
        <input type="number" class="form-control form-control-sm"
               name="weather_refresh_minutes" id="weather_refresh_minutes"
               v-model.number="store.config.weather_refresh_minutes"
               min="1" max="120" step="1" style="max-width:120px" />
        <div class="form-text text-muted small">How often to fetch new weather data (1-120 minutes). Lower values use more API calls.</div>
      </div>
    </div>
    <image-upload-card :store="store" />
    </div>
  `,
});
