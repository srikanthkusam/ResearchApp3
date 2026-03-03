<script>
  import '../app.css';
  import { API_BASE } from '$lib/api.js';
  let { children } = $props();

  // ── Sidebar state ──
  let sidebarOpen = $state(true);
  let sessions = $state([]);
  let activeSessionId = $state('');

  async function loadSessions() {
    try {
      const resp = await fetch(`${API_BASE}/api/sessions`);
      if (resp.ok) sessions = await resp.json();
    } catch { /* ignore */ }
  }

  async function deleteSession(id) {
    try {
      await fetch(`${API_BASE}/api/sessions/${id}`, { method: 'DELETE' });
      sessions = sessions.filter(s => s.id !== id);
      if (activeSessionId === id) {
        activeSessionId = '';
        window.dispatchEvent(new CustomEvent('new-chat'));
      }
    } catch { /* ignore */ }
  }

  function selectSession(session) {
    activeSessionId = session.id;
    window.dispatchEvent(new CustomEvent('load-session', { detail: session }));
  }

  function newChat() {
    activeSessionId = '';
    window.dispatchEvent(new CustomEvent('new-chat'));
  }

  // Listen for session updates from the page
  function handleSessionUpdate(e) {
    const { session_id } = e.detail;
    activeSessionId = session_id;
    loadSessions();
  }

  $effect(() => {
    loadSessions();
    window.addEventListener('session-updated', handleSessionUpdate);
    return () => window.removeEventListener('session-updated', handleSessionUpdate);
  });

  function formatDate(iso) {
    const d = new Date(iso);
    const now = new Date();
    const diff = now - d;
    if (diff < 60000) return 'Just now';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    if (diff < 604800000) return `${Math.floor(diff / 86400000)}d ago`;
    return d.toLocaleDateString();
  }
</script>

<div class="flex h-screen overflow-hidden bg-[#191A1A] text-[#E8E8E8]">
  <!-- Sidebar -->
  <aside
    class="shrink-0 flex flex-col border-r border-[#2a2a2a] bg-[#1e1e1e] transition-all duration-200
           {sidebarOpen ? 'w-64' : 'w-0 overflow-hidden'}"
  >
    <!-- Sidebar header -->
    <div class="flex items-center justify-between px-3 py-3 border-b border-[#2a2a2a]">
      <button onclick={newChat}
        class="flex items-center gap-2 px-3 py-2 w-full rounded-lg bg-[#2a2a2a] hover:bg-[#333]
               text-sm font-medium transition-colors cursor-pointer">
        <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4"/>
        </svg>
        New Chat
      </button>
    </div>

    <!-- Session list -->
    <div class="flex-1 overflow-y-auto py-2 space-y-0.5 research-scroll">
      {#each sessions as session (session.id)}
        <div class="group flex items-center mx-2 rounded-lg
                    {activeSessionId === session.id ? 'bg-[#2a2a2a]' : 'hover:bg-[#252525]'}
                    transition-colors">
          <button onclick={() => selectSession(session)}
            class="flex-1 text-left px-3 py-2.5 min-w-0 cursor-pointer">
            <div class="text-sm truncate {activeSessionId === session.id ? 'text-[#e8e8e8]' : 'text-[#999]'}">
              {session.title}
            </div>
            <div class="text-[10px] text-[#555] mt-0.5">{formatDate(session.updated_at)}</div>
          </button>
          <button onclick={() => deleteSession(session.id)}
            class="opacity-0 group-hover:opacity-100 p-1.5 mr-1 rounded hover:bg-[#333]
                   text-[#555] hover:text-red-400 transition-all cursor-pointer"
            aria-label="Delete session">
            <svg class="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
            </svg>
          </button>
        </div>
      {/each}
      {#if sessions.length === 0}
        <p class="px-4 py-6 text-xs text-[#555] text-center">No conversations yet</p>
      {/if}
    </div>
  </aside>

  <!-- Main content -->
  <div class="flex-1 flex flex-col min-w-0 overflow-hidden">
    <!-- Toggle sidebar button -->
    <button onclick={() => sidebarOpen = !sidebarOpen}
      class="fixed top-3 left-3 z-50 p-1.5 rounded-lg bg-[#242424] border border-[#333]
             hover:bg-[#2a2a2a] transition-colors cursor-pointer
             {sidebarOpen ? 'hidden' : ''}"
      aria-label="Toggle sidebar">
      <svg class="w-4 h-4 text-[#777]" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
        <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h16M4 12h16M4 18h16"/>
      </svg>
    </button>

    <div class="flex-1 overflow-y-auto">
      {@render children()}
    </div>
  </div>
</div>
