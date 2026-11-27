import {api} from './api.js';
import {escapeHtml,initNavigation,initTheme,toast} from './common.js';

const faqList=document.querySelector('#faq-list');
const faqSearch=document.querySelector('#faq-search');
const contactForm=document.querySelector('#contact-form');
const contactStatus=document.querySelector('#contact-status');
let faqs=[];

function renderFaqs(query=''){
  const term=query.trim().toLowerCase();
  const matches=faqs.filter(item=>!term||[item.category,item.intent,item.answer,...item.examples].some(value=>value.toLowerCase().includes(term)));
  if(!matches.length){faqList.innerHTML='<div class="empty">No matching questions. Try another keyword or contact the support team.</div>';return}
  faqList.innerHTML=matches.slice(0,8).map(item=>`<article class="faq-item"><div class="faq-item-top"><span class="faq-category">${escapeHtml(item.category)}</span></div><h3>${escapeHtml(item.examples[0]||item.intent)}</h3><p>${escapeHtml(item.answer)}</p></article>`).join('');
}

initNavigation();
initTheme();

api.get('/support/faqs').then(data=>{faqs=data;renderFaqs(faqSearch.value)}).catch(error=>{faqList.innerHTML='<div class="empty">FAQs are unavailable right now. Start the Flask backend to connect to the campus knowledge base.</div>';toast(error.message)});
faqSearch.addEventListener('input',()=>renderFaqs(faqSearch.value));

contactForm.addEventListener('submit',async event=>{
  event.preventDefault();
  contactStatus.textContent='';
  if(!contactForm.reportValidity())return;
  const button=contactForm.querySelector('button[type="submit"]');
  button.disabled=true;
  button.textContent='Sending…';
  try{
    const result=await api.post('/support/contact',Object.fromEntries(new FormData(contactForm)));
    contactForm.reset();
    contactStatus.textContent=`Your support request was received. Reference #${result.id}.`;
    toast('Your message was sent successfully.');
  }catch(error){
    contactStatus.textContent=error.message;
    toast(error.message);
  }finally{
    button.disabled=false;
    button.innerHTML='Send message <span aria-hidden="true">↗</span>';
  }
});
