<script>
  import { marked } from 'marked';
  import { tick } from 'svelte';
  import { API_BASE } from '$lib/api.js';

  // ── State ───────────────────────────────────────────────
  let query = $state('');
  let submittedQuery = $state('');
  let phase = $state('idle'); // 'idle' | 'researching' | 'done'
  let searching = $state(false);
  let answer = $state('');
  let streamingAnswer = $state('');
  let sources = $state([]);
  let steps = $state([]);
  let error = $state('');
  let threadId = $state('');
  let sessionId = $state('');
  let researchOpen = $state(true);

  /** @type {HTMLElement | null} */
  let stepsEl = $state(null);

  // ── Derived ─────────────────────────────────────────────
  let displayAnswer = $derived(answer || streamingAnswer);
  let renderedAnswer = $derived(displayAnswer ? marked.parse(displayAnswer) : '');
  let searchCount = $derived(steps.filter(s => s.type === 'source' && s.action === 'search').length);
  let readCount = $derived(steps.filter(s => s.type === 'source' && s.action === 'fetch').length);
  let uniqueSources = $derived(sources.filter((s, i, arr) => arr.findIndex(x => x.url === s.url) === i));
  // Show user-facing steps: searches, reads, meaningful thinking, plans
  let visibleSteps = $derived.by(() => {
    const seenFetchUrls = new Set();
    const seenSearchQueries = new Set();
    return steps.filter(s => {
      if (s.type === 'plan') return true;
      if (s.type === 'source') {
        // Deduplicate reads of the same URL
        if (s.action === 'fetch') {
          if (seenFetchUrls.has(s.content)) return false;
          seenFetchUrls.add(s.content);
        }
        // Deduplicate identical search queries
        if (s.action === 'search') {
          if (seenSearchQueries.has(s.content)) return false;
          seenSearchQueries.add(s.content);
        }
        return true;
      }
      // Show thoughts, but hide failures, empty thoughts, and raw JSON/code blocks
      if (s.type === 'thought') {
        const c = (s.content || '').toLowerCase();
        if (c.includes('could not access') || c.includes('could not fetch') || c.includes('no relevant content') || c.includes('does not discuss') || c.includes('no data or statements') || c.includes('could not extract') || c.trim().length < 10) return false;
        // Hide raw JSON/code blocks (structured data dumps)
        const trimmed = (s.content || '').trim();
        if (trimmed.startsWith('```') || trimmed.startsWith('{') || trimmed.startsWith('[')) return false;
        return true;
      }
      return false;
    });
  });

  /** Clean thought content: strip agent prefixes, markdown headers, Key Points boilerplate */
  function cleanThought(content, agent) {
    if (!content) return '';
    let cleaned = content;
    // Remove agent prefix (e.g. "deep-researcher: ...")
    const prefixes = ['deep-researcher:', 'page-reader:', 'research-orchestrator:'];
    for (const p of prefixes) {
      if (cleaned.trimStart().startsWith(p)) {
        cleaned = cleaned.trimStart().slice(p.length).trimStart();
        break;
      }
    }
    if (agent) {
      const agentPrefix = agent + ':';
      if (cleaned.trimStart().startsWith(agentPrefix)) {
        cleaned = cleaned.trimStart().slice(agentPrefix.length).trimStart();
      }
    }
    // Strip markdown headers (## Key Points from URL)
    cleaned = cleaned.replace(/^#+\s*Key Points from\s+https?:\/\/\S+/i, '').trimStart();
    // Strip "Topic: ..." line
    cleaned = cleaned.replace(/^Topic:\s*[^\n]+\n?/i, '').trimStart();
    // Strip remaining markdown header markers
    cleaned = cleaned.replace(/^#+\s*/gm, '');
    // Strip "Could not access URL" messages to a brief note
    cleaned = cleaned.replace(/^Could not access https?:\/\/\S+/i, 'Could not access this page');
    // Strip markdown bold/italic markers
    cleaned = cleaned.replace(/\*\*([^*]+)\*\*/g, '$1').replace(/\*([^*]+)\*/g, '$1');
    // Collapse multiple newlines and leading bullets into readable text
    cleaned = cleaned.replace(/\n+/g, ' ').replace(/\s{2,}/g, ' ').trim();
    return cleaned;
  }

  /** Clean subagent display name */
  function cleanAgentLabel(name, status) {
    const labels = {
      'page-reader': status === 'active' ? 'Analyzing page content' : 'Page analysis complete',
    };
    return labels[name] || (status === 'active' ? `Starting ${name}` : `${name} complete`);
  }

  /** Clean plan todo text: remove internal agent names */
  function cleanPlanText(text) {
    if (!text) return '';
    return text
      .replace(/\bdeep-researcher\s*(sub)?agents?\b/gi, 'research agents')
      .replace(/\bpage-reader\s*(sub)?agents?\b/gi, 'page analysis')
      .replace(/\bresearch-orchestrator\b/gi, 'orchestrator')
      .replace(/\bsearxng_search\b/gi, 'web search')
      .replace(/\bwrite_file\b/gi, 'save')
      .replace(/\bMarkdown\b/g, 'formatted');
  }

  const suggestions = [
    'Latest breakthroughs in quantum computing',
    'How does mRNA vaccine technology work?',
    'State of AI regulation worldwide',
    'Compare Rust vs Go for backend development',
  ];

  // ── Session events from layout ─────────────────────────
  function handleNewChat() {
    phase = 'idle';
    query = '';
    submittedQuery = '';
    answer = '';
    streamingAnswer = '';
    steps = [];
    sources = [];
    error = '';
    threadId = '';
    sessionId = '';
  }

  async function handleLoadSession(e) {
    const session = e.detail;
    try {
      const resp = await fetch(`${API_BASE}/api/sessions/${session.id}`);
      if (!resp.ok) return;
      const data = await resp.json();
      sessionId = data.id;
      threadId = data.thread_id;
      submittedQuery = data.title;

      // Find last user message and assistant answer
      const msgs = data.messages || [];
      const lastUser = msgs.filter(m => m.role === 'user').pop();
      const lastAssistant = msgs.filter(m => m.role === 'assistant').pop();

      if (lastUser) submittedQuery = lastUser.content;
      answer = lastAssistant?.content || '';
      streamingAnswer = '';
      steps = [];
      sources = [];
      error = '';
      phase = answer ? 'done' : 'idle';
      researchOpen = false;
    } catch { /* ignore */ }
  }

  $effect(() => {
    window.addEventListener('new-chat', handleNewChat);
    window.addEventListener('load-session', handleLoadSession);
    return () => {
      window.removeEventListener('new-chat', handleNewChat);
      window.removeEventListener('load-session', handleLoadSession);
    };
  });

  // ── Helpers ─────────────────────────────────────────────
  function getDomain(url) {
    try { return new URL(url).hostname.replace('www.', ''); }
    catch { return url; }
  }

  async function scrollSteps() {
    await tick();
    if (stepsEl) stepsEl.scrollTop = stepsEl.scrollHeight;
  }

  // ── Search handler ──────────────────────────────────────
  async function handleSearch(q) {
    const searchQuery = (q || query).trim();
    if (!searchQuery || searching) return;

    submittedQuery = searchQuery;
    query = '';
    searching = true;
    phase = 'researching';
    answer = '';
    streamingAnswer = '';
    steps = [];
    sources = [];
    error = '';
    researchOpen = true;

    try {
      const resp = await fetch(`${API_BASE}/api/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: searchQuery,
          thread_id: threadId || undefined,
          session_id: sessionId || undefined,
        }),
      });

      if (!resp.ok) throw new Error(`Server error: ${resp.status}`);
      if (!resp.body) throw new Error('No response body');

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done: streamDone, value } = await reader.read();
        if (streamDone) break;

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() ?? '';

        for (const part of parts) {
          const line = part.trim();
          if (!line.startsWith('data: ')) continue;
          try {
            const event = JSON.parse(line.slice(6));
            processEvent(event);
            await scrollSteps();
          } catch { /* ignore malformed */ }
        }
      }
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      searching = false;
      if (!error && phase !== 'done') phase = 'done';
    }
  }

  // ── SSE event processor ─────────────────────────────────
  /** @param {Record<string, any>} evt */
  function processEvent(evt) {
    switch (evt.type) {
      case 'thread':
        threadId = evt.thread_id;
        if (evt.session_id) {
          sessionId = evt.session_id;
          window.dispatchEvent(new CustomEvent('session-updated', { detail: { session_id: evt.session_id } }));
        }
        break;

      case 'thought': {
        const last = steps.at(-1);
        if (last?.type === 'thought' && last?.agent === (evt.agent || '')) {
          last.content += evt.content;
        } else {
          steps.push({ id: crypto.randomUUID(), type: 'thought', content: evt.content, agent: evt.agent });
        }
        break;
      }

      case 'source':
        steps.push({
          id: crypto.randomUUID(), type: 'source',
          action: evt.action, content: evt.action === 'search' ? evt.query : evt.url,
          url: evt.url, category: evt.category, agent: evt.agent,
        });
        if (evt.action === 'fetch' && evt.url) {
          sources.push({ url: evt.url, agent: evt.agent });
        }
        break;

      case 'tool':
        steps.push({
          id: crypto.randomUUID(), type: 'tool', name: evt.name,
          content: typeof evt.args === 'object' ? JSON.stringify(evt.args) : String(evt.args ?? ''),
          agent: evt.agent,
        });
        break;

      case 'subagent':
        steps.push({
          id: crypto.randomUUID(), type: 'subagent', name: evt.agent,
          status: evt.status, content: evt.status === 'active' ? `Delegating to ${evt.agent}` : `${evt.agent} completed`,
        });
        break;

      case 'plan':
        if (evt.todos && Array.isArray(evt.todos)) {
          const todos = evt.todos.map(t =>
            typeof t === 'string' ? { text: t, status: 'pending' }
              : { text: t.content || t.description || t.title || '', status: t.status || 'pending' }
          );
          // Update existing plan step for same agent, or create new one
          const agentKey = evt.agent || '';
          const existingPlan = steps.findIndex(s => s.type === 'plan' && (s.agent || '') === agentKey);
          if (existingPlan >= 0) {
            steps[existingPlan].todos = todos;
          } else {
            steps.push({
              id: crypto.randomUUID(), type: 'plan',
              todos,
              agent: evt.agent,
            });
          }
        }
        break;

      case 'answer_token':
        streamingAnswer += evt.content;
        break;

      case 'answer_clear':
        streamingAnswer = '';
        break;

      case 'answer':
        answer = evt.content;
        streamingAnswer = '';
        researchOpen = false;
        break;

      case 'sources':
        if (evt.urls) {
          for (const url of evt.urls) {
            if (!sources.some(s => s.url === url)) sources.push({ url });
          }
        }
        break;

      case 'done':
        phase = 'done';
        break;

      case 'error':
        error = evt.content;
        phase = 'done';
        break;
    }
  }

  function handleKeydown(/** @type {KeyboardEvent} */ e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSearch();
    }
  }

  function newSearch() {
    phase = 'idle';
    searching = false;
    query = '';
    submittedQuery = '';
    answer = '';
    streamingAnswer = '';
    steps = [];
    sources = [];
    error = '';
    threadId = '';
    sessionId = '';
  }
</script>

<svelte:head>
  <title>{phase === 'idle' ? 'Deep Search' : `${submittedQuery} — Deep Search`}</title>
</svelte:head>

<div class="min-h-full bg-[#191A1A] text-[#E8E8E8]">

  {#if phase === 'idle'}
  <!-- ═══════════════ HERO SEARCH ═══════════════ -->
  <div class="flex flex-col items-center justify-center min-h-[80vh] px-4 fade-in">
    <!-- Branding -->
    <div class="flex items-center gap-3.5 mb-10">
      <div class="w-11 h-11 rounded-2xl bg-gradient-to-br from-teal-400 to-cyan-600
                  flex items-center justify-center text-white font-bold text-lg
                  shadow-lg shadow-teal-500/20">
        D
      </div>
      <h1 class="text-3xl font-semibold tracking-tight">Deep Search</h1>
    </div>

    <!-- Search input -->
    <div class="w-full max-w-2xl">
      <div class="relative bg-[#242424] border border-[#333] rounded-2xl shadow-2xl shadow-black/50
                  focus-within:border-teal-500/50 focus-within:shadow-teal-500/5 transition-all duration-300">
        <textarea
          bind:value={query}
          onkeydown={handleKeydown}
          placeholder="What do you want to research?"
          rows="3"
          class="w-full bg-transparent px-5 py-4 pr-14 text-[15px] resize-none
                 focus:outline-none placeholder-[#555] leading-relaxed"
        ></textarea>
        <button
          onclick={() => handleSearch()}
          disabled={!query.trim()}
          aria-label="Search"
          class="absolute right-3 bottom-3 w-9 h-9 rounded-xl
                 bg-teal-500 hover:bg-teal-400 disabled:bg-[#333] disabled:text-[#555]
                 flex items-center justify-center transition-all duration-200 cursor-pointer"
        >
          <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3"/>
          </svg>
        </button>
      </div>

      <!-- Suggestion chips -->
      <div class="flex flex-wrap gap-2 mt-5 justify-center">
        {#each suggestions as s}
          <button
            onclick={() => handleSearch(s)}
            class="px-3.5 py-1.5 text-xs text-[#777] bg-[#242424] border border-[#333]
                   rounded-full hover:border-[#555] hover:text-[#aaa] transition-colors cursor-pointer"
          >{s}</button>
        {/each}
      </div>
    </div>

    <p class="mt-10 text-[13px] text-[#444]">Deep research powered by AI</p>
  </div>

  {:else}
  <!-- ═══════════════ RESULTS VIEW ═══════════════ -->

  <!-- Sticky top bar -->
  <header class="sticky top-0 z-40 bg-[#191A1A]/80 backdrop-blur-xl border-b border-[#2a2a2a]">
    <div class="max-w-3xl mx-auto px-4 py-3 flex items-center gap-3">
      <button onclick={newSearch} class="flex items-center gap-2.5 shrink-0 hover:opacity-80 transition-opacity cursor-pointer">
        <div class="w-7 h-7 rounded-lg bg-gradient-to-br from-teal-400 to-cyan-600
                    flex items-center justify-center text-white font-bold text-[11px]">D</div>
        <span class="text-sm font-semibold hidden sm:inline">Deep Search</span>
      </button>
    </div>
  </header>

  <main class="max-w-3xl mx-auto px-4 py-8 space-y-6 fade-in">
    <!-- Submitted query -->
    <h2 class="text-[22px] font-semibold leading-snug tracking-tight">{submittedQuery}</h2>

    <!-- ── Research Progress ── -->
    <div class="bg-[#242424] border border-[#333] rounded-2xl overflow-hidden">
      <button
        onclick={() => researchOpen = !researchOpen}
        class="w-full px-5 py-4 flex items-center justify-between hover:bg-[#292929] transition-colors cursor-pointer"
      >
        <div class="flex items-center gap-3">
          {#if searching}
            <div class="w-5 h-5 border-2 border-teal-400 border-t-transparent rounded-full animate-spin"></div>
            <span class="text-sm font-medium text-teal-400">Researching</span>
          {:else if phase === 'done' && !error}
            <svg class="w-5 h-5 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="text-sm font-medium text-emerald-400">Research complete</span>
          {:else}
            <svg class="w-5 h-5 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
            </svg>
            <span class="text-sm font-medium text-red-400">Error</span>
          {/if}

          <div class="flex items-center gap-2 text-xs text-[#666]">
            {#if searchCount > 0}<span>{searchCount} {searchCount === 1 ? 'search' : 'searches'}</span>{/if}
            {#if readCount > 0}<span class="text-[#444]">·</span><span>{readCount} {readCount === 1 ? 'page' : 'pages'} read</span>{/if}
            {#if uniqueSources.length > 0}<span class="text-[#444]">·</span><span>{uniqueSources.length} {uniqueSources.length === 1 ? 'source' : 'sources'}</span>{/if}
          </div>
        </div>

        <svg
          class="w-4 h-4 text-[#555] transition-transform duration-200 shrink-0
                 {researchOpen ? 'rotate-180' : ''}"
          fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7"/>
        </svg>
      </button>

      {#if researchOpen}
        <div class="border-t border-[#333]">
          <div bind:this={stepsEl} class="max-h-80 overflow-y-auto px-5 py-3 space-y-0.5 research-scroll">
            {#each visibleSteps as step (step.id)}

              {#if step.type === 'source'}
                <div class="flex items-center gap-2.5 py-1.5 text-xs group">
                  <span class="w-5 text-center shrink-0 text-sm leading-none">{step.action === 'search' ? '🔍' : '🌐'}</span>
                  <span class="text-[#777]">
                    {step.action === 'search' ? 'Searching' : 'Reading'}
                  </span>
                  <span class="text-[#58a6ff] truncate" title={step.content}>
                    {step.action === 'search' ? `"${step.content}"` : getDomain(step.content)}
                  </span>
                </div>

              {:else if step.type === 'thought'}
                <div class="flex items-start gap-2.5 py-1 text-xs">
                  <span class="w-5 text-center shrink-0 text-sm leading-none mt-px">💭</span>
                  <span class="text-[#888] line-clamp-2 leading-relaxed italic">
                    {cleanThought(step.content, step.agent)}
                  </span>
                </div>

              {:else if step.type === 'plan'}
                <div class="flex items-start gap-2.5 py-1.5 text-xs">
                  <span class="w-5 text-center shrink-0 text-sm leading-none mt-px">📋</span>
                  <div class="text-amber-400/80 leading-relaxed space-y-0.5">
                    {#each step.todos || [] as todo}
                      <div class="flex items-center gap-1.5">
                        <span class="shrink-0">{todo.status === 'completed' || todo.status === 'done' ? '✅' : todo.status === 'in_progress' ? '⏳' : '○'}</span>
                        <span class="{todo.status === 'completed' || todo.status === 'done' ? 'text-emerald-400/60 line-through' : ''}">{cleanPlanText(todo.text)}</span>
                      </div>
                    {/each}
                  </div>
                </div>
              {/if}

            {/each}

            {#if searching && steps.length === 0}
              <div class="flex items-center gap-2.5 py-3 text-xs text-[#555]">
                <div class="w-3.5 h-3.5 border-2 border-[#555] border-t-transparent rounded-full animate-spin"></div>
                Starting research…
              </div>
            {/if}
          </div>
        </div>
      {/if}
    </div>

    <!-- ── Sources ── -->
    {#if uniqueSources.length > 0}
      <div>
        <h3 class="text-xs font-semibold text-[#666] uppercase tracking-wider mb-3">
          Sources <span class="text-[#444] font-normal">({uniqueSources.length})</span>
        </h3>
        <div class="flex gap-2 overflow-x-auto pb-2 sources-scroll">
          {#each uniqueSources as source, i}
            <a
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              class="flex items-center gap-2 px-3 py-2 bg-[#242424] border border-[#333]
                     rounded-xl text-xs hover:border-[#555] hover:bg-[#2a2a2a]
                     transition-colors shrink-0 max-w-[220px] group"
            >
              <img
                src="https://www.google.com/s2/favicons?sz=16&domain={getDomain(source.url)}"
                alt="" class="w-4 h-4 rounded-sm opacity-70 group-hover:opacity-100"
                onerror={(e) => { e.target.style.display = 'none'; }}
              />
              <span class="truncate text-[#999] group-hover:text-[#ccc]">{getDomain(source.url)}</span>
              <span class="text-[#444] shrink-0 font-mono text-[10px]">{i + 1}</span>
            </a>
          {/each}
        </div>
      </div>
    {/if}

    <!-- ── Error ── -->
    {#if error}
      <div class="bg-red-950/30 border border-red-900/40 rounded-2xl p-5 fade-in">
        <div class="flex items-center gap-2 text-red-400 text-sm font-medium mb-1.5">
          <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
          </svg>
          Error
        </div>
        <p class="text-red-300/70 text-sm leading-relaxed">{error}</p>
      </div>
    {/if}

    <!-- ── Answer ── -->
    {#if displayAnswer}
      <div class="fade-in">
        <div class="prose prose-invert prose-sm max-w-none
                    prose-headings:text-white prose-headings:font-semibold
                    prose-h1:text-lg prose-h2:text-base prose-h3:text-sm
                    prose-p:text-[#ccc] prose-p:leading-[1.8]
                    prose-a:text-teal-400 prose-a:no-underline hover:prose-a:underline
                    prose-strong:text-white
                    prose-code:text-teal-300 prose-code:bg-[#2a2a2a] prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded
                    prose-pre:bg-[#242424] prose-pre:border prose-pre:border-[#333] prose-pre:rounded-xl
                    prose-li:text-[#ccc] prose-li:leading-[1.8]
                    prose-blockquote:border-teal-500/40 prose-blockquote:text-[#999]
                    prose-hr:border-[#333]
                    prose-img:rounded-xl">
          {@html renderedAnswer}
        </div>
        {#if searching}
          <span class="inline-block w-0.5 h-4 bg-teal-400 animate-pulse ml-0.5 align-text-bottom"></span>
        {/if}
      </div>
    {:else if searching}
      <div class="flex items-center gap-3 py-8 text-[#555]">
        <div class="flex gap-1">
          <span class="w-1.5 h-1.5 rounded-full bg-teal-500 animate-bounce" style="animation-delay: 0s"></span>
          <span class="w-1.5 h-1.5 rounded-full bg-teal-500 animate-bounce" style="animation-delay: 0.15s"></span>
          <span class="w-1.5 h-1.5 rounded-full bg-teal-500 animate-bounce" style="animation-delay: 0.3s"></span>
        </div>
        <span class="text-sm">Generating answer…</span>
      </div>
    {/if}

    <!-- ── Follow-up input ── -->
    {#if phase === 'done' && !error}
      <div class="pt-6 border-t border-[#2a2a2a] fade-in">
        <div class="relative bg-[#242424] border border-[#333] rounded-2xl
                    focus-within:border-teal-500/50 transition-all duration-200">
          <textarea
            bind:value={query}
            onkeydown={handleKeydown}
            placeholder="Ask a follow-up…"
            rows="2"
            class="w-full bg-transparent px-5 py-3.5 pr-14 text-sm resize-none
                   focus:outline-none placeholder-[#555] leading-relaxed"
          ></textarea>
          <button
            onclick={() => handleSearch()}
            disabled={!query.trim() || searching}
            aria-label="Send follow-up"
            class="absolute right-3 bottom-3 w-8 h-8 rounded-lg
                   bg-teal-500 hover:bg-teal-400 disabled:bg-[#333] disabled:text-[#555]
                   flex items-center justify-center transition-colors cursor-pointer"
          >
            <svg class="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
              <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3"/>
            </svg>
          </button>
        </div>
      </div>
    {/if}

    <!-- Bottom padding -->
    <div class="h-12"></div>
  </main>
  {/if}
</div>


