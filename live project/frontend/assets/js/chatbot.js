import {api} from './api.js';
import {escapeHtml,initTheme,session,toast,logout} from './common.js';

const messages=document.querySelector('#messages');
const form=document.querySelector('#chat-form');
const question=document.querySelector('#question');
const sendButton=form.querySelector('button[type="submit"]');
const clearButton=document.querySelector('#clear-chat');
const params=new URLSearchParams(location.search);
let assistantSlug=params.get('assistant')||'student-services';
let conversationId=null;
let busy=false;
let account;
let assistant;
let assistants=[];
let legacyConversation=false;

function assistantTitle(){return assistant?.name||'Student Support Assistant'}

function setAssistant(next){
  assistant=next;
  document.querySelector('#chat-title').textContent=assistantTitle();
  document.querySelector('#assistant-label').textContent=assistant?.description||'Student support assistant';
  document.querySelectorAll('#category-list a').forEach(link=>link.classList.toggle('active',link.dataset.slug===assistantSlug));
}

function appendMessage(role,content,metadata={}){
  const item=document.createElement('div');
  item.className=`message ${role}`;
  const text=document.createElement('div');
  text.textContent=content;
  item.append(text);
  if(metadata.sources?.length){
    const source=document.createElement('small');
    source.className='message-source';
    source.textContent=`Source: ${metadata.sources.join(', ')}`;
    item.append(source);
  }
  if(role==='assistant'&&metadata.id){
    const feedback=document.createElement('div');
    feedback.className='message-feedback';
    feedback.setAttribute('aria-label','Rate this answer');
    for(let rating=1;rating<=5;rating++){
      const button=document.createElement('button');
      button.type='button';
      button.textContent='★';
      button.title=`Rate ${rating} out of 5`;
      button.setAttribute('aria-label',`Rate ${rating} out of 5`);
      button.addEventListener('click',async()=>{
        try{await api.post('/student/feedback',{message_id:metadata.id,rating});feedback.textContent='Thanks for your feedback.'}
        catch(error){toast(error.message)}
      });
      feedback.append(button);
    }
    item.append(feedback);
  }
  messages.append(item);
  messages.scrollTop=messages.scrollHeight;
  return item;
}

function welcome(){
  messages.replaceChildren();
  appendMessage('assistant',`Hi ${account?.user?.name?.split(' ')[0]||'there'}! I’m the ${assistantTitle()}. Choose a suggested question or ask about this department. Information is demo guidance; confirm important details with your university.`);
}

function setBusy(value){
  busy=value;
  sendButton.disabled=value;
  question.disabled=value;
  sendButton.innerHTML=value?'Sending…':'Send <span aria-hidden="true">↑</span>';
}

function renderSuggestions(items){
  const target=document.querySelector('#suggestions');
  target.replaceChildren();
  items.slice(0,5).forEach(text=>{
    const button=document.createElement('button');
    button.className='suggestion';
    button.type='button';
    button.textContent=text;
    target.append(button);
  });
}

async function refreshHistory(){
  const target=document.querySelector('#history-list');
  const path=legacyConversation?'/conversations':`/assistants/${encodeURIComponent(assistantSlug)}/conversations`;
  const items=await api.get(path);
  target.innerHTML=items.length?items.slice(0,6).map(item=>`<a class="recent-card" href="chatbot.html?assistant=${encodeURIComponent(item.assistant_slug||'general')}&id=${item.id}"${Number(item.id)===Number(conversationId)?' aria-current="page"':''}><span><strong>${escapeHtml(item.title)}</strong><small>${item.message_count} messages</small></span></a>`).join(''):'<div class="empty">No saved chats yet.</div>';
}

async function loadAssistant(slug){
  assistantSlug=slug;
  assistant=assistants.find(item=>item.slug===slug)||null;
  if(!assistant){assistant=assistants.find(item=>item.slug==='student-services')||null;assistantSlug=assistant?.slug||'student-services'}
  setAssistant(assistant);
  const links=document.querySelector('#category-list');
  links.innerHTML=assistants.map(item=>`<a class="sidebar-link${item.slug===assistantSlug?' active':''}" data-slug="${escapeHtml(item.slug)}" href="chatbot.html?assistant=${encodeURIComponent(item.slug)}">${escapeHtml(item.icon)} ${escapeHtml(item.name)}</a>`).join('');
  const suggestions=await api.get(`/assistants/${encodeURIComponent(assistantSlug)}/suggestions`);
  renderSuggestions(suggestions);
  await refreshHistory();
}

async function send(text){
  const content=text.trim();
  if(!content||busy)return;
  appendMessage('user',content);
  question.value='';
  setBusy(true);
  const typing=document.createElement('div');
  typing.className='message assistant typing';
  typing.setAttribute('role','status');
  typing.setAttribute('aria-label','Assistant is typing');
  typing.innerHTML='<span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span>';
  messages.append(typing);
  messages.scrollTop=messages.scrollHeight;
  try{
    if(assistantSlug==='student-services'&&!conversationId){
      const route=await api.post('/assistants/route',{content});
      if(route.routed&&route.assistant.slug!==assistantSlug){
        assistantSlug=route.assistant.slug;
        assistant=route.assistant;
        setAssistant(assistant);
        history.replaceState(null,'',`?assistant=${encodeURIComponent(assistantSlug)}`);
        const suggestions=await api.get(`/assistants/${encodeURIComponent(assistantSlug)}/suggestions`);
        renderSuggestions(suggestions);
      }
    }
    const language=document.querySelector('#language').value;
    const data={content,conversation_id:conversationId,language:language==='auto'?undefined:language};
    const path=legacyConversation?'/chatbot/message':`/assistants/${encodeURIComponent(assistantSlug)}/message`;
    const result=await api.post(path,data);
    conversationId=result.conversation_id;
    typing.remove();
    appendMessage('assistant',result.message.content,{id:result.message.id,sources:result.message.sources});
    clearButton.disabled=false;
    renderSuggestions(result.related_questions||[]);
    await refreshHistory();
  }catch(error){
    typing.remove();
    appendMessage('assistant',"I couldn’t reach the support service. Check the backend connection and try again.");
    toast(error.message);
  }finally{
    setBusy(false);
    question.focus();
  }
}

async function startNewChat(){
  conversationId=null;
  legacyConversation=false;
  clearButton.disabled=true;
  renderSuggestions([]);
  history.replaceState(null,'',`?assistant=${encodeURIComponent(assistantSlug)}`);
  welcome();
  try{renderSuggestions(await api.get(`/assistants/${encodeURIComponent(assistantSlug)}/suggestions`))}
  catch(error){toast(error.message)}
  question.focus();
}

initTheme();

try{
  account=await session(true);
  if(account){
    document.querySelector('#logout').addEventListener('click',()=>logout().catch(error=>toast(error.message)));
    document.querySelector('#new-chat').addEventListener('click',()=>startNewChat().catch(error=>toast(error.message)));
    assistants=await api.get('/assistants');
    const requestedConversation=params.get('id');
    if(requestedConversation){
      const conversationData=await api.get(`/conversations/${encodeURIComponent(requestedConversation)}`);
      conversationId=conversationData.id;
      if(conversationData.assistant_slug&&conversationData.assistant_slug!=='general')assistantSlug=conversationData.assistant_slug;
      else legacyConversation=true;
    }
    await loadAssistant(assistantSlug);
    clearButton.addEventListener('click',async()=>{
      if(!conversationId){welcome();return}
      if(!window.confirm('Delete this conversation and all its messages?'))return;
      clearButton.disabled=true;
      try{
        const path=legacyConversation?`/conversations/${conversationId}`:`/assistants/${encodeURIComponent(assistantSlug)}/conversations/${conversationId}`;
        await api.del(path);
        conversationId=null;
        legacyConversation=false;
        renderSuggestions([]);
        welcome();
        await refreshHistory();
        toast('Conversation deleted.');
      }catch(error){clearButton.disabled=false;toast(error.message)}
    });
    form.addEventListener('submit',event=>{event.preventDefault();send(question.value)});
    question.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();form.requestSubmit()}});
    document.querySelector('#suggestions').addEventListener('click',event=>{if(event.target.matches('.suggestion'))send(event.target.textContent)});
    if(requestedConversation){
      const data=legacyConversation?await api.get(`/conversations/${encodeURIComponent(requestedConversation)}`):await api.get(`/assistants/${encodeURIComponent(assistantSlug)}/conversations/${encodeURIComponent(requestedConversation)}`);
      messages.replaceChildren();
      data.messages.forEach(item=>appendMessage(item.role==='user'?'user':'assistant',item.content,{id:item.role==='assistant'?item.id:null}));
      clearButton.disabled=false;
    }else{
      welcome();
      const prompt=params.get('q');
      if(prompt){question.value=prompt;question.focus()}
    }
    document.querySelector('#voice-input').addEventListener('click',()=>{
      const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
      if(!Recognition){document.querySelector('#voice-status').textContent='Voice input is not supported by this browser.';return}
      const recognition=new Recognition();
      const language=document.querySelector('#language').value;
      recognition.lang=language==='hi'?'hi-IN':language==='te'?'te-IN':'en-IN';
      recognition.onstart=()=>{document.querySelector('#voice-status').textContent='Listening…'};
      recognition.onerror=event=>{document.querySelector('#voice-status').textContent=`Voice input failed: ${event.error}.`};
      recognition.onend=()=>{document.querySelector('#voice-status').textContent='Voice input finished.'};
      recognition.onresult=event=>{question.value=event.results[0][0].transcript;question.focus()};
      recognition.start();
    });
  }
}catch(error){
  toast(error.message);
  messages.innerHTML='<div class="empty">The assistant could not load. Check your connection and sign in again.</div>';
}
