import {api} from './api.js';
import {escapeHtml,initTheme,session,toast,logout} from './common.js';

const assistantGrid=document.querySelector('#assistant-grid');
const faqList=document.querySelector('#faq-list');
const faqSearch=document.querySelector('#faq-search');
const globalSearch=document.querySelector('#global-search');
const globalResults=document.querySelector('#global-results');
let faqs=[];
let assistants=[];
let searchTimer;

function renderFaqs(query=''){
  const term=query.trim().toLowerCase();
  const results=faqs.filter(item=>[item.category,item.intent,item.answer,...item.examples].some(value=>value.toLowerCase().includes(term))).slice(0,6);
  faqList.innerHTML=results.length?results.map(item=>{
    const assistant=assistants.find(value=>value.category_slug===item.category_slug);
    const href=assistant?`chatbot.html?assistant=${encodeURIComponent(assistant.slug)}&q=${encodeURIComponent(item.examples[0]||item.intent)}`:`chatbot.html?q=${encodeURIComponent(item.examples[0]||item.intent)}`;
    return `<a class="faq-row" href="${href}">${escapeHtml(item.examples[0]||item.intent)}<span>${escapeHtml(item.category)} →</span></a>`;
  }).join(''):'<div class="empty">No matching questions. Try another search.</div>';
}

function renderSearch(items){
  globalResults.innerHTML=items.length?items.map(item=>`<a class="recent-card" href="chatbot.html?assistant=${encodeURIComponent(item.assistant_slug)}&q=${encodeURIComponent(item.question)}"><span><strong>${escapeHtml(item.question)}</strong><small>${escapeHtml(item.assistant_name)} · ${escapeHtml(item.answer)}</small></span><span aria-hidden="true">→</span></a>`).join(''):'<div class="empty">No matching demo information. Try a different phrase.</div>';
}

initTheme();
document.querySelector('#logout').addEventListener('click',()=>logout().catch(error=>toast(error.message)));

try{
  const account=await session(true);
  if(account){
    const [dashboard,faqData,assistantData]=await Promise.all([api.get('/student/dashboard'),api.get('/support/faqs'),api.get('/assistants')]);
    document.querySelector('#name').textContent=dashboard.user.name.split(' ')[0];
    faqs=faqData;
    assistants=assistantData;
    assistantGrid.innerHTML=assistants.map(item=>`<a class="card category-card" href="chatbot.html?assistant=${encodeURIComponent(item.slug)}"><span class="category-icon" aria-hidden="true">${escapeHtml(item.icon)}</span><strong>${escapeHtml(item.name)}</strong><small>${escapeHtml(item.description)}</small><small>${item.entry_count} sample ${item.entry_count===1?'topic':'topics'}</small></a>`).join('');
    renderFaqs();
    faqSearch.addEventListener('input',()=>renderFaqs(faqSearch.value));
    globalSearch.addEventListener('input',()=>{
      clearTimeout(searchTimer);
      const term=globalSearch.value.trim();
      if(term.length<2){globalResults.innerHTML='<div class="empty">Enter at least 2 characters to search.</div>';return}
      globalResults.innerHTML='<div class="empty">Searching all assistants…</div>';
      searchTimer=setTimeout(async()=>{
        try{renderSearch(await api.get(`/assistants/search?q=${encodeURIComponent(term)}`))}
        catch(error){globalResults.innerHTML='<div class="empty">Search is unavailable. Please try again.</div>';toast(error.message)}
      },220);
    });
    document.querySelector('#attendance-form').addEventListener('submit',async event=>{
      event.preventDefault();
      const form=new FormData(event.currentTarget);
      const resultTarget=document.querySelector('#attendance-result');
      try{
        const result=await api.post('/student/attendance/calculate',{total_classes:Number(form.get('total_classes')),attended_classes:Number(form.get('attended_classes'))});
        const shortage=result.additional_consecutive_attendances_to_reach_threshold;
        resultTarget.textContent=`Attendance: ${result.percentage}% · Demo threshold: ${result.demo_threshold_percent}%. ${result.at_or_above_demo_threshold?'At or above':'Below'} the demo threshold${shortage?`; attend ${shortage} consecutive additional classes to reach it`:''}. ${result.disclaimer}`;
      }catch(error){resultTarget.textContent=error.message;toast(error.message)}
    });
    document.querySelector('#grievance-form').addEventListener('submit',async event=>{
      event.preventDefault();
      const values=Object.fromEntries(new FormData(event.currentTarget));
      try{const item=await api.post('/student/grievances',values);toast(`Concern submitted (#${item.id}).`);event.currentTarget.reset()}
      catch(error){toast(error.message)}
    });
    document.querySelector('#recent').innerHTML=dashboard.recent_conversations.length?dashboard.recent_conversations.map(item=>`<a class="recent-card" href="chatbot.html?assistant=${encodeURIComponent(item.assistant_slug||'student-services')}&id=${item.id}"><span><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.assistant_slug||'Assistant')} · ${item.message_count} messages</small></span><span aria-hidden="true">→</span></a>`).join(''):'<div class="empty">No conversations yet. Ask your first question.</div>';
    document.querySelector('#announcements').innerHTML=dashboard.announcements.length?dashboard.announcements.map(item=>`<article class="announcement-card"><strong>${escapeHtml(item.title)}</strong><p>${escapeHtml(item.content)}</p></article>`).join(''):'<div class="empty">No published announcements. Verified reminders will appear here when available.</div>';
  }
}catch(error){
  toast(error.message);
  assistantGrid.innerHTML='<div class="empty">Assistants could not be loaded. Please refresh after checking the backend connection.</div>';
  faqList.innerHTML='<div class="empty">FAQs are unavailable right now.</div>';
  document.querySelector('#recent').innerHTML='<div class="empty">Conversations could not be loaded.</div>';
  document.querySelector('#announcements').innerHTML='<div class="empty">Updates could not be loaded.</div>';
}
