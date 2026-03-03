import { $ as head, e as escape_html, a0 as attr, a1 as ensure_array_like } from "../../chunks/index.js";
import "marked";
function _page($$renderer, $$props) {
  $$renderer.component(($$renderer2) => {
    let query = "";
    const suggestions = [
      "Latest breakthroughs in quantum computing",
      "How does mRNA vaccine technology work?",
      "State of AI regulation worldwide",
      "Compare Rust vs Go for backend development"
    ];
    head("1uha8ag", $$renderer2, ($$renderer3) => {
      $$renderer3.title(($$renderer4) => {
        $$renderer4.push(`<title>${escape_html("Deep Search")}</title>`);
      });
    });
    $$renderer2.push(`<div class="min-h-screen bg-[#191A1A] text-[#E8E8E8]">`);
    {
      $$renderer2.push("<!--[-->");
      $$renderer2.push(`<div class="flex flex-col items-center justify-center min-h-screen px-4 fade-in"><div class="flex items-center gap-3.5 mb-10"><div class="w-11 h-11 rounded-2xl bg-gradient-to-br from-teal-400 to-cyan-600 flex items-center justify-center text-white font-bold text-lg shadow-lg shadow-teal-500/20">D</div> <h1 class="text-3xl font-semibold tracking-tight">Deep Search</h1></div> <div class="w-full max-w-2xl"><div class="relative bg-[#242424] border border-[#333] rounded-2xl shadow-2xl shadow-black/50 focus-within:border-teal-500/50 focus-within:shadow-teal-500/5 transition-all duration-300"><textarea placeholder="What do you want to research?" rows="3" class="w-full bg-transparent px-5 py-4 pr-14 text-[15px] resize-none focus:outline-none placeholder-[#555] leading-relaxed">`);
      const $$body = escape_html(query);
      if ($$body) {
        $$renderer2.push(`${$$body}`);
      }
      $$renderer2.push(`</textarea> <button${attr("disabled", !query.trim(), true)} aria-label="Search" class="absolute right-3 bottom-3 w-9 h-9 rounded-xl bg-teal-500 hover:bg-teal-400 disabled:bg-[#333] disabled:text-[#555] flex items-center justify-center transition-all duration-200 cursor-pointer"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5"><path stroke-linecap="round" stroke-linejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3"></path></svg></button></div> <div class="flex flex-wrap gap-2 mt-5 justify-center"><!--[-->`);
      const each_array = ensure_array_like(suggestions);
      for (let $$index = 0, $$length = each_array.length; $$index < $$length; $$index++) {
        let s = each_array[$$index];
        $$renderer2.push(`<button class="px-3.5 py-1.5 text-xs text-[#777] bg-[#242424] border border-[#333] rounded-full hover:border-[#555] hover:text-[#aaa] transition-colors cursor-pointer">${escape_html(s)}</button>`);
      }
      $$renderer2.push(`<!--]--></div></div> <p class="mt-10 text-[13px] text-[#444]">Autonomous deep research with AI agents</p></div>`);
    }
    $$renderer2.push(`<!--]--></div>`);
  });
}
export {
  _page as default
};
