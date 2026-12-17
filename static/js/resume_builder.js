(() => {
  const form = document.getElementById('resume-form');
  if (!form) return;
  // A safe live content preview: textContent prevents user-entered HTML from being rendered.
  const previewMap = {
    name: document.getElementById('live-name'),
    headline: document.getElementById('live-headline'),
    email: document.getElementById('live-contact'),
    summary: document.getElementById('live-summary')
  };
  const updatePreview = () => {
    Object.entries(previewMap).forEach(([field, node]) => {
      const input = form.querySelector(`[name="${field}"]`);
      if (node && input) node.textContent = input.value.trim() || ({name:'Your Name',headline:'Professional headline',email:'',summary:'Your professional summary will appear here.'}[field]);
    });
    const skillsNode = document.getElementById('live-skills');
    const skillsInput = form.querySelector('[name="skills"]');
    if (skillsNode && skillsInput) skillsNode.textContent = skillsInput.value.trim().replace(/[;,]+/g, ' · ') || 'Your skills will appear here.';
  };
  form.addEventListener('input', updatePreview);
  updatePreview();
  const readRows = (selector, keys) => Array.from(document.querySelectorAll(selector)).map(row => {
    const item = {};
    keys.forEach(key => { item[key] = row.querySelector(`[data-key="${key}"]`)?.value.trim() || ''; });
    return item;
  }).filter(item => Object.values(item).some(Boolean));
  form.addEventListener('submit', () => {
    document.getElementById('experiences-json').value = JSON.stringify(readRows('.experience-row', ['role','company','location','dates','details']));
    document.getElementById('projects-json').value = JSON.stringify(readRows('.project-row', ['name','link','details']));
  });
  document.getElementById('add-experience')?.addEventListener('click', () => document.getElementById('experience-list').append(document.getElementById('experience-template').content.cloneNode(true)));
  document.getElementById('add-project')?.addEventListener('click', () => document.getElementById('project-list').append(document.getElementById('project-template').content.cloneNode(true)));
  document.addEventListener('click', event => {
    const remove = event.target.closest('.remove-row');
    if (remove) remove.closest('.repeat-card')?.remove();
    const ai = event.target.closest('[data-ai],.ai-bullet');
    if (ai) improve(ai);
  });
  async function improve(button) {
    const row = button.closest('.experience-row');
    const target = button.dataset.ai === 'summary' ? document.getElementById('summary') : row?.querySelector('[data-key="details"]');
    if (!target || !target.value.trim()) { alert('Add some source text first.'); return; }
    const original = button.textContent;
    button.disabled = true; button.textContent = 'Working…';
    try {
      const csrf = document.querySelector('meta[name="csrf-token"]')?.content || document.querySelector('input[name="_csrf"]')?.value || '';
      const response = await fetch('/resume-builder/ai/suggest', {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf}, body:JSON.stringify({text:target.value,kind:button.dataset.ai || 'bullets'})});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'AI suggestion unavailable');
      if (confirm('Replace the current text with this AI suggestion?\n\n' + result.suggestion)) target.value = result.suggestion;
    } catch (error) { alert(error.message); }
    finally { button.disabled = false; button.textContent = original; }
  }
})();