/**
 * Custom colour theme editor - revealed under the Colour Theme dropdown
 * on the System page when "Custom" is selected.  One row per theme
 * colour key (metadata listed from the backend): the config key, a short
 * description of where the colour is used, and a colour selector (native
 * picker + hex text entry pair).  Long table: starts truncated to
 * TABLE_PREVIEW_ROWS rows with a show-all button underneath.  Values
 * live in store.customThemeColours and are serialised into the hidden
 * custom_colour_themes_json input at submit time - the payload always
 * covers every row, visible or not.  The editor is always mounted
 * (v-show on the host element) so the hidden input is posted with every
 * save, like the brightness-schedule editor.
 */

import { defineComponent, nextTick } from "./vendor.js";

const TABLE_PREVIEW_ROWS = 8;

export default defineComponent({
  name: "CustomThemeEditor",
  props: {
    store: { type: Object, required: true },
  },
  data() {
    return {
      expanded: false,
    };
  },
  computed: {
    visibleRows() {
      const rows = this.store.ui.colourThemeKeys;
      return this.expanded ? rows : rows.slice(0, TABLE_PREVIEW_ROWS);
    },
    toggleLabel() {
      const total = this.store.ui.colourThemeKeys.length;
      return this.expanded ? "Show fewer" : `Show all ${total} colours`;
    },
  },
  methods: {
    toggleExpanded() {
      const wasExpanded = this.expanded;
      this.expanded = !wasExpanded;
      if (!wasExpanded) return; // expanding grows downward - no reposition
      // Collapsing shortens the page beneath the user's thumb: scroll
      // back to the table top so they don't land mid-page.  nextTick
      // waits for the shorter table to render first.  The scroll margin
      // clears the sticky navbar.
      nextTick(() => {
        const table = this.$refs.tableTop;
        if (!table || typeof table.scrollIntoView !== "function") return;
        const reduceMotion =
          typeof window.matchMedia === "function" &&
          window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        table.scrollIntoView({
          behavior: reduceMotion ? "auto" : "smooth",
          block: "start",
        });
      });
    },
  },
  template: `
    <div>
      <input type="hidden" name="custom_colour_themes_json"
             :value="store.customColourThemesJson()" />

      <div ref="tableTop" class="table-responsive" style="scroll-margin-top: 4.75rem">
        <table class="table table-sm align-middle mb-2" style="max-width:680px">
          <thead class="table-light">
            <tr>
              <th scope="col" style="width:30%">Key</th>
              <th scope="col" style="width:46%">Where it's used</th>
              <th scope="col" style="width:24%" class="text-end">Colour</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in visibleRows" :key="entry.key">
              <td><code>{{ entry.key }}</code></td>
              <td class="small text-muted">{{ entry.desc }}</td>
              <td>
                <div class="d-flex justify-content-end align-items-center gap-2">
                  <input type="text" class="form-control form-control-sm font-monospace"
                         :class="{ 'is-invalid': !store.customThemeColourValid(entry.key) }"
                         style="max-width:96px" maxlength="7"
                         v-model="store.customThemeColours[entry.key]"
                         :aria-label="'Hex colour for ' + entry.key" />
                  <input type="color" class="form-control form-control-color form-control-sm"
                         :value="store.customThemeColours[entry.key]"
                         @input="store.customThemeColours[entry.key] = $event.target.value"
                         :aria-label="'Pick colour for ' + entry.key" />
                </div>
                <span v-if="!store.customThemeColourValid(entry.key)"
                      class="small text-danger">
                  Use a 6-digit hex value like #1a2b3c
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <button type="button" class="btn btn-sm btn-outline-secondary mb-2"
              :aria-expanded="expanded ? 'true' : 'false'"
              @click="toggleExpanded">
        <i :class="expanded ? 'bi bi-chevron-contract me-1' : 'bi bi-chevron-expand me-1'"></i>{{ toggleLabel }}
      </button>

      <div class="form-text text-muted small">
        Colours are saved with this form and applied after the display restarts.
      </div>
    </div>
  `,
});
