<script setup>
import { ref, onMounted, computed } from 'vue';
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import { toastError } from '@/services/notify'
import api from '@/services/api.js';

const items = ref([]);
const categoriesRaw = ref([]);
const loading = ref(true);
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('kitchen-inventory', () => (loading.value ? null : items.value.length), { max: 6, fallback: 3 })
const searchQuery = ref('');
const activeCategory = ref('all');
const editingItem = ref(null);
const togglingItems = ref({});

const addonStatus = ref({});

const fetchMenuData = async () => {
  loading.value = true;
  try {
    const [menuRes, catRes] = await Promise.all([
      api.get('/menu_item/all'),
      api.get('/category/all')
    ]);

    items.value = menuRes.data.map(item => ({
      ...item,
      add_ons: item.add_ons || {},
      disabled_add_ons: item.disabled_add_ons || {}
    }));

    categoriesRaw.value = catRes.data;

    // Build addonStatus: enabled add-ons = true, disabled add-ons = false
    items.value.forEach(item => {
      if (item.add_ons) {
        Object.keys(item.add_ons).forEach(name => {
          addonStatus.value[`${item.id}-${name}`] = true;
        });
      }
      if (item.disabled_add_ons) {
        Object.keys(item.disabled_add_ons).forEach(name => {
          addonStatus.value[`${item.id}-${name}`] = false;
        });
      }
    });

  } catch (err) {
    console.error("Fetch Data Error:", err);
  } finally {
    loading.value = false;
  }
};

const visibleCategories = computed(() => {
  return categoriesRaw.value.filter(cat => 
    items.value.some(item => item.category_id === cat.id)
  );
});

const filteredItems = computed(() => {
  return items.value.filter(item => {
    const matchesSearch = item.name.toLowerCase().includes(searchQuery.value.toLowerCase());
    const matchesCategory = activeCategory.value === 'all' || item.category_id === activeCategory.value;
    return matchesSearch && matchesCategory;
  });
});

const openAddonEditor = (item) => {
  const copy = JSON.parse(JSON.stringify(item));
  // Merge all add-ons (enabled + disabled) for display
  copy.all_add_ons = { ...(copy.add_ons || {}), ...(copy.disabled_add_ons || {}) };
  // Flips stay in this draft until Done; closing the drawer throws it away
  draftAddons.value = Object.fromEntries(
    Object.keys(copy.all_add_ons).map(name => [name, !!addonStatus.value[`${copy.id}-${name}`]])
  );
  editingItem.value = copy;
};

const draftAddons = ref({});
const savingAddons = ref(false);

const toggleAddon = (addonName) => {
  draftAddons.value[addonName] = !draftAddons.value[addonName];
};

const closeAddonEditor = () => {
  if (savingAddons.value) return;
  editingItem.value = null;
};

const confirmAddonChanges = async () => {
  const itemId = editingItem.value.id;
  const changed = Object.keys(draftAddons.value)
    .filter(name => draftAddons.value[name] !== !!addonStatus.value[`${itemId}-${name}`]);

  savingAddons.value = true;
  try {
    // One at a time: the endpoint rewrites the whole add-on map from what it
    // reads, so parallel requests for the same item would overwrite each other.
    for (const addonName of changed) {
      const res = await api.patch(`/menu_item/${itemId}/addon_availability`, {
        addon_name: addonName,
        enabled: draftAddons.value[addonName]
      });

      addonStatus.value[`${itemId}-${addonName}`] = draftAddons.value[addonName];

      // Update the local items array
      const idx = items.value.findIndex(i => i.id === itemId);
      if (idx !== -1) {
        items.value[idx].add_ons = res.data.add_ons || {};
        items.value[idx].disabled_add_ons = res.data.disabled_add_ons || {};
      }
    }
    editingItem.value = null;
  } catch (err) {
    console.error('Failed to toggle add-on:', err);
    toastError('Failed to update add-on availability');
  } finally {
    savingAddons.value = false;
  }
};

// The endpoint flips availability server-side, so one request per click
// and no second click on the same item until the first one returns.
const toggleAvailability = async (item) => {
  if (togglingItems.value[item.id]) return;
  togglingItems.value[item.id] = true;
  const previous = item.available;
  item.available = !previous;

  try {
    const res = await api.patch(`/menu_item/${item.id}/availability`);
    item.available = res.data.available;
  } catch (err) {
    item.available = previous;
    console.error("Save Error:", err);
    toastError("Failed to save: " + (err.response?.data?.detail || "Connection error"));
  } finally {
    delete togglingItems.value[item.id];
  }
};

onMounted(fetchMenuData);
</script>

<template>
  <div class="flex-1 flex flex-col">
    <div class="w-full max-w-7xl mx-auto flex-1 flex flex-col px-4 sm:px-6 py-6 md:py-8 text-gray-900 antialiased">

      <div class="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 mb-5 md:mb-6">
        <div class="text-left">
          <h1 class="staff-title">Menu Availability</h1>
          <p class="staff-subtitle mt-1">Switch dishes on or off, tap a dish to manage its add-ons</p>
        </div>

        <div class="relative w-full lg:w-96 group">
          <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-staff-primary transition-colors pointer-events-none">search</span>
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Search dish name..."
            aria-label="Search dish name"
            class="staff-input pl-12 rounded-full shadow-sm border-gray-100"
          />
        </div>
      </div>

      <template v-if="loading">
        <p class="sr-only" role="status">Loading menu…</p>
        <div aria-hidden="true" data-testid="inventory-skeleton">
          <div class="flex gap-2 overflow-x-auto no-scrollbar -mx-4 px-4 sm:-mx-6 sm:px-6 py-1 mb-4">
            <div v-for="(w, i) in ['w-24', 'w-20', 'w-28', 'w-20']" :key="i" class="h-8 rounded-full overflow-hidden shrink-0" :class="w" data-testid="inventory-skeleton-chip">
              <span class="skeleton-block"></span>
            </div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3 sm:gap-4">
            <div v-for="n in skeletonCount" :key="n" class="flex items-center justify-between gap-3 p-3 rounded-2xl border shadow-sm bg-white border-gray-100" data-testid="inventory-skeleton-card">
              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="size-16 rounded-xl overflow-hidden shrink-0"><span class="skeleton-block"></span></div>
                <div class="min-w-0 flex-1">
                  <span class="skeleton-line h-5" :class="['w-3/4', 'w-1/2', 'w-2/3'][n % 3]"></span>
                  <span class="skeleton-line h-4 w-14 mt-1.5"></span>
                  <div class="mt-1.5 w-20 h-5 rounded-full overflow-hidden"><span class="skeleton-block"></span></div>
                </div>
              </div>
              <div class="flex flex-col items-end gap-1.5 shrink-0 pr-1">
                <div class="w-12 h-7 rounded-full overflow-hidden"><span class="skeleton-block"></span></div>
                <div class="w-14 h-[18px] rounded-full overflow-hidden"><span class="skeleton-block"></span></div>
              </div>
            </div>
          </div>
        </div>
      </template>
      <template v-else>

      <div v-if="visibleCategories.length"class="flex gap-2 overflow-x-auto no-scrollbar -mx-4 px-4 sm:-mx-6 sm:px-6 py-1 mb-4">
        <button
          type="button"
          @click="activeCategory = 'all'"
          :class="activeCategory === 'all' ? 'staff-chip-active' : 'bg-white shadow-sm'"
          class="staff-chip shrink-0"
        >All Items</button>
        <button
          v-for="cat in visibleCategories"
          :key="cat.id"
          type="button"
          @click="activeCategory = cat.id"
          :class="activeCategory === cat.id ? 'staff-chip-active' : 'bg-white shadow-sm'"
          class="staff-chip shrink-0"
        >
          {{ cat.name }}
        </button>
      </div>

      <div v-if="filteredItems.length === 0" class="flex flex-col items-center justify-center h-[40vh] text-gray-400 gap-3">
        <div class="size-20 rounded-full bg-white shadow-sm flex items-center justify-center">
          <span class="material-symbols-outlined text-5xl text-staff-primary/60">search_off</span>
        </div>
        <p class="font-semibold text-gray-500">No dishes found</p>
      </div>

      <div v-else class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3 sm:gap-4">
        <div
          v-for="item in filteredItems" :key="item.id"
          @click="openAddonEditor(item)"
          :class="[
            !item.available ? 'bg-red-50/60 border-red-100' : 'bg-white border-gray-100 hover:shadow-md',
            editingItem?.id === item.id ? 'ring-2 ring-staff-primary' : ''
          ]"
          class="flex items-center justify-between gap-3 p-3 rounded-2xl border shadow-sm transition-all cursor-pointer active:scale-[0.98]"
        >
          <div class="flex items-center gap-3 min-w-0">
            <div :class="!item.available ? 'bg-white text-gray-300' : 'bg-orange-50 text-staff-primary'" class="size-16 rounded-xl flex items-center justify-center relative overflow-hidden shrink-0">
              <img v-if="item.image_url" :src="item.image_url" :alt="item.name" class="size-full object-cover" :class="!item.available ? 'grayscale opacity-60' : ''" />
              <span v-else class="material-symbols-outlined text-2xl">restaurant</span>
              <div v-if="!item.available" class="absolute inset-0 bg-red-500/5 backdrop-blur-[1px] flex items-center justify-center">
                <span class="material-symbols-outlined text-red-600 text-2xl font-bold">block</span>
              </div>
            </div>
            <div class="min-w-0">
              <h4 :class="!item.available ? 'text-gray-400 line-through' : 'text-gray-900'" class="text-base font-bold tracking-tight truncate leading-tight">{{ item.name }}</h4>
              <p class="mt-1 text-sm font-bold" :class="item.available ? 'text-staff-primary' : 'text-gray-400'">{{ Number(item.price).toFixed(2) }}฿</p>
              <span class="mt-1 inline-flex items-center gap-0.5 text-[11px] font-semibold text-gray-500 bg-gray-100 rounded-full px-2 py-0.5">
                {{ Object.keys(item.add_ons || {}).length + Object.keys(item.disabled_add_ons || {}).length }} Add-ons
                <span class="material-symbols-outlined text-sm leading-none">chevron_right</span>
              </span>
            </div>
          </div>

          <div class="flex flex-col items-end gap-1.5 shrink-0 pr-1" @click.stop>
            <label class="relative inline-flex items-center cursor-pointer" :class="togglingItems[item.id] ? 'opacity-50 pointer-events-none' : ''">
              <input type="checkbox" :checked="item.available" class="sr-only peer" :aria-label="`${item.name} available`" @change="toggleAvailability(item)">
              <div class="w-12 h-7 bg-gray-200 rounded-full peer peer-checked:after:translate-x-5 peer-checked:bg-green-500 peer-focus-visible:ring-2 peer-focus-visible:ring-staff-primary/40 after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:shadow after:rounded-full after:h-6 after:w-6 after:transition-all transition-colors"></div>
            </label>
            <span :class="item.available ? 'bg-green-50 text-green-600' : 'bg-gray-100 text-gray-400'" class="text-[10px] font-bold px-2 py-0.5 rounded-full">
              {{ item.available ? 'Available' : 'Disabled' }}
            </span>
          </div>
        </div>
      </div>
      </template>
    </div>

    <transition name="fade">
      <div v-if="editingItem" class="fixed inset-0 z-[65] bg-gray-900/30" @click="closeAddonEditor"></div>
    </transition>

    <transition name="slide-right">
      <aside v-if="editingItem" class="fixed top-0 right-0 bottom-0 z-[70] w-full sm:w-[28rem] bg-white sm:rounded-l-[2rem] shadow-2xl p-6 md:p-8 flex flex-col">
        <div class="flex justify-between items-start gap-3 mb-5 shrink-0">
          <div class="min-w-0">
            <h3 class="staff-title leading-tight">Manage Add-ons</h3>
            <p class="text-sm font-semibold text-staff-primary mt-1 truncate">{{ editingItem.name }}</p>
          </div>
          <button @click="closeAddonEditor" :disabled="savingAddons" aria-label="Close" class="w-10 h-10 shrink-0 rounded-full bg-gray-100 text-gray-500 hover:bg-gray-200 flex items-center justify-center transition-transform active:scale-90 disabled:opacity-30">
            <span class="material-symbols-outlined text-xl">close</span>
          </button>
        </div>

        <div class="flex-1 overflow-y-auto -mx-1 px-1 custom-scrollbar">
          <div v-if="Object.keys(editingItem.all_add_ons).length === 0" class="flex flex-col items-center justify-center h-full text-gray-400 gap-3">
            <div class="size-20 rounded-full bg-gray-50 flex items-center justify-center">
              <span class="material-symbols-outlined text-5xl text-staff-primary/60">info</span>
            </div>
            <p class="font-semibold text-gray-500">No add-ons available</p>
          </div>

          <div v-else class="grid grid-cols-1 gap-2.5 content-start">
            <div v-for="(price, name) in editingItem.all_add_ons" :key="name"
              class="flex items-center justify-between gap-3 p-4 rounded-2xl border transition-all duration-300"
              :class="draftAddons[name] ? 'border-gray-100 bg-gray-50' : 'border-red-100 bg-red-50/60'"
            >
              <div class="flex flex-col min-w-0">
                <span class="font-bold transition-colors text-sm break-words" :class="draftAddons[name] ? 'text-gray-900' : 'text-gray-400 line-through'">{{ name }}</span>
                <span class="text-xs font-bold" :class="draftAddons[name] ? 'text-staff-primary' : 'text-gray-300'">{{ Number(price).toFixed(2) }}฿</span>
              </div>
              <label class="relative inline-flex items-center cursor-pointer shrink-0" :class="savingAddons ? 'opacity-50 pointer-events-none' : ''">
                <input type="checkbox" :checked="draftAddons[name]" class="sr-only peer" :aria-label="`${name} available`" @change="toggleAddon(name)">
                <div class="w-12 h-7 bg-gray-200 rounded-full peer peer-checked:after:translate-x-5 peer-checked:bg-green-500 peer-focus-visible:ring-2 peer-focus-visible:ring-staff-primary/40 after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:shadow after:rounded-full after:h-6 after:w-6 after:transition-all transition-colors"></div>
              </label>
            </div>
          </div>
        </div>

        <div class="pt-5 border-t border-gray-100 mt-4 shrink-0">
          <button @click="confirmAddonChanges" :disabled="savingAddons" class="staff-btn w-full py-3.5 text-base disabled:cursor-wait">
            <span v-if="savingAddons" class="animate-spin size-4 border-2 border-white/30 border-t-white rounded-full"></span>
            Done
          </button>
        </div>
      </aside>
    </transition>
  </div>
</template>

<style scoped>
.slide-right-enter-active,
.slide-right-leave-active {
  transition: transform 0.3s ease;
}
.slide-right-enter-from,
.slide-right-leave-to {
  transform: translateX(100%);
}
</style>
