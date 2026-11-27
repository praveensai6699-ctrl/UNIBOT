import {api} from './api.js';
import {escapeHtml,session,toast,logout} from './common.js';

const page=document.body.dataset.page;
const account=await session(true);
if(!account?.user||account.user.role!=='admin'){
  location.href='../login.html';
}else{
  document.querySelector('#logout')?.addEventListener('click',()=>logout().catch(error=>toast(error.message)));

  if(page==='admin-dashboard'){
    try{
      const data=await api.get('/admin/analytics/overview');
      for(const [key,value] of Object.entries(data)){
        const target=document.querySelector(`#${key}`);
        if(target)target.textContent=value;
      }
    }catch(error){toast(error.message)}
  }

  if(page==='admin-analytics'){
    try{
      const [stats,assistants]=await Promise.all([api.get('/admin/analytics/overview'),api.get('/admin/analytics/assistants')]);
      document.querySelector('#cards').innerHTML=Object.entries(stats).map(([key,value])=>`<div class="card stat"><strong>${escapeHtml(String(value))}</strong><span>${escapeHtml(key.replaceAll('_',' '))}</span></div>`).join('');
      const maximum=Math.max(1,...assistants.map(item=>item.conversation_count));
      const target=document.querySelector('#assistant-usage');
      function render(filter=''){
        const filtered=assistants.filter(item=>item.name.toLowerCase().includes(filter.toLowerCase()));
        target.innerHTML=filtered.length?filtered.map(item=>`<div class="usage-row"><span>${escapeHtml(item.name)}</span><div class="usage-track" role="img" aria-label="${item.conversation_count} conversations"><span style="width:${item.conversation_count/maximum*100}%"></span></div><strong>${item.conversation_count}</strong></div>`).join(''):'<div class="empty">No assistants match.</div>';
      }
      render();
      document.querySelector('#analytics-filter').addEventListener('input',event=>render(event.target.value));
    }catch(error){toast(error.message)}
  }

  if(page==='knowledge-base'){
    const form=document.querySelector('#entry-form');
    let entries=[];
    async function loadEntries(){
      const [data,categories]=await Promise.all([api.get('/admin/knowledge-base'),api.get('/admin/categories')]);
      entries=data;
      document.querySelector('#category_id').innerHTML=categories.map(item=>`<option value="${item.id}">${escapeHtml(item.name)}</option>`).join('');
      document.querySelector('#entries').innerHTML=entries.map(item=>`<tr><td>${escapeHtml(item.intent)}</td><td>${escapeHtml(item.category)}</td><td>${item.is_active?'Active':'Inactive'}</td><td><button class="button button-quiet" data-action="edit" data-id="${item.id}">Edit</button> <button class="button danger" data-action="delete" data-id="${item.id}">Delete</button></td></tr>`).join('');
    }
    function resetForm(){
      form.reset();
      form.elements.is_active.checked=true;
      delete form.dataset.id;
      document.querySelector('#form-title').textContent='Add guidance';
      document.querySelector('#save-entry').textContent='Save entry';
      document.querySelector('#cancel-edit').classList.add('hide');
    }
    document.querySelector('#cancel-edit').addEventListener('click',resetForm);
    form.addEventListener('submit',async event=>{
      event.preventDefault();
      const data=Object.fromEntries(new FormData(form));
      data.category_id=Number(data.category_id);
      data.examples=data.examples.split('\n').map(value=>value.trim()).filter(Boolean);
      data.is_active=form.elements.is_active.checked;
      try{
        if(form.dataset.id)await api.put(`/admin/knowledge-base/${form.dataset.id}`,data);
        else await api.post('/admin/knowledge-base',data);
        resetForm();
        await loadEntries();
        toast('Knowledge entry saved.');
      }catch(error){toast(error.message)}
    });
    document.querySelector('#entries').addEventListener('click',async event=>{
      const button=event.target.closest('button[data-id]');
      if(!button)return;
      const entry=entries.find(item=>item.id===Number(button.dataset.id));
      if(!entry)return;
      if(button.dataset.action==='edit'){
        form.dataset.id=entry.id;
        form.elements.category_id.value=entry.category_id;
        form.elements.intent.value=entry.intent;
        form.elements.answer.value=entry.answer;
        form.elements.examples.value=entry.examples.join('\n');
        form.elements.source_reference.value=entry.source_reference;
        form.elements.is_active.checked=entry.is_active;
        document.querySelector('#form-title').textContent='Edit guidance';
        document.querySelector('#save-entry').textContent='Update entry';
        document.querySelector('#cancel-edit').classList.remove('hide');
        form.scrollIntoView({behavior:'smooth',block:'start'});
      }else if(button.dataset.action==='delete'&&confirm('Delete this knowledge entry?')){
        try{await api.del(`/admin/knowledge-base/${entry.id}`);await loadEntries();toast('Knowledge entry deleted.')}
        catch(error){toast(error.message)}
      }
    });
    try{await loadEntries()}catch(error){toast(error.message)}
  }

  if(page==='admin-announcements'){
    const form=document.querySelector('form');
    let announcements=[];
    async function loadAnnouncements(){
      announcements=await api.get('/admin/announcements');
      document.querySelector('#entries').innerHTML=announcements.length?announcements.map(item=>`<article class="card"><div class="faq-item-top"><b>${escapeHtml(item.title)}</b><span class="tag">${item.is_published?'Published':'Draft'}</span></div><p>${escapeHtml(item.content)}</p><button class="button button-quiet" data-action="edit" data-id="${item.id}">Edit</button> <button class="button button-quiet" data-action="summarize" data-id="${item.id}">Summarize</button> <button class="button danger" data-action="delete" data-id="${item.id}">Delete</button></article>`).join(''):'<div class="empty">No announcements.</div>';
    }
    form.addEventListener('submit',async event=>{
      event.preventDefault();
      const data=Object.fromEntries(new FormData(form));
      data.is_published=form.elements.is_published.checked;
      try{
        if(form.dataset.id)await api.put(`/admin/announcements/${form.dataset.id}`,data);
        else await api.post('/admin/announcements',data);
        form.reset();delete form.dataset.id;
        await loadAnnouncements();toast('Announcement saved.');
      }catch(error){toast(error.message)}
    });
    document.querySelector('#entries').addEventListener('click',async event=>{
      const button=event.target.closest('button[data-id]');
      if(!button)return;
      const item=announcements.find(value=>value.id===Number(button.dataset.id));
      if(!item)return;
      try{
        if(button.dataset.action==='edit'){
          form.dataset.id=item.id;form.elements.title.value=item.title;form.elements.content.value=item.content;form.elements.is_published.checked=item.is_published;
          form.querySelector('button[type="submit"],button:not([data-action])').textContent='Update announcement';
          form.scrollIntoView({behavior:'smooth',block:'start'});
        }else if(button.dataset.action==='delete'&&confirm('Delete this announcement?')){
          await api.del(`/admin/announcements/${item.id}`);await loadAnnouncements();toast('Announcement deleted.');
        }else if(button.dataset.action==='summarize'){
          const result=await api.post(`/admin/announcements/${item.id}/summarize`,{});
          window.alert(`${result.notice}\n\n${result.summary}\n\nLocal extractive summary; review before sharing.`);
        }
      }catch(error){toast(error.message)}
    });
    try{await loadAnnouncements()}catch(error){toast(error.message)}
  }

  if(page==='support-requests'){
    try{
      const requests=await api.get('/admin/support/requests');
      document.querySelector('#requests').innerHTML=requests.length?requests.map(item=>`<article class="card"><div class="faq-item-top"><strong>${escapeHtml(item.topic)}</strong><span class="tag">${escapeHtml(item.status)}</span></div><p>${escapeHtml(item.message)}</p><p class="muted">${escapeHtml(item.name)} · <a href="mailto:${encodeURIComponent(item.email)}">${escapeHtml(item.email)}</a></p><small class="muted">${new Date(item.created_at).toLocaleString()}</small></article>`).join(''):'<div class="empty">No support requests have been received.</div>';
    }catch(error){toast(error.message)}
  }

  if(page==='admin-documents'){
    try{
      const assistants=await api.get('/assistants');
      document.querySelector('#document-assistant').innerHTML=assistants.map(item=>`<option value="${escapeHtml(item.slug)}">${escapeHtml(item.name)}</option>`).join('');
      async function loadDocuments(){
        const documents=await api.get('/admin/documents');
        document.querySelector('#documents').innerHTML=documents.length?documents.map(item=>`<article class="card"><strong>${escapeHtml(item.filename)}</strong><p class="muted">${escapeHtml(item.assistant_slug)} · ${item.characters.toLocaleString()} extracted characters</p><small class="muted">${new Date(item.created_at).toLocaleString()}</small><p><button class="button danger" data-delete-document="${item.id}">Delete document</button></p></article>`).join(''):'<div class="empty">No documents uploaded.</div>';
      }
      document.querySelector('#document-form').addEventListener('submit',async event=>{
        event.preventDefault();
        try{await api.upload('/admin/documents',new FormData(event.currentTarget));event.currentTarget.reset();await loadDocuments();toast('PDF text extracted and saved.')}
        catch(error){toast(error.message)}
      });
      document.querySelector('#documents').addEventListener('click',async event=>{
        const id=event.target.dataset.deleteDocument;
        if(id&&confirm('Delete this document and remove it from assistant search?')){
          try{await api.del(`/admin/documents/${id}`);await loadDocuments();toast('Document deleted.')}
          catch(error){toast(error.message)}
        }
      });
      await loadDocuments();
    }catch(error){toast(error.message)}
  }

  if(page==='admin-feedback'){
    try{
      const items=await api.get('/admin/feedback');
      document.querySelector('#feedback').innerHTML=items.length?items.map(item=>`<article class="card"><div class="faq-item-top"><strong>${escapeHtml(item.assistant_slug)} · ${'★'.repeat(item.rating)}${'☆'.repeat(5-item.rating)}</strong><span class="muted">${escapeHtml(item.student)} · ${new Date(item.created_at).toLocaleString()}</span></div><p><strong>Answer:</strong> ${escapeHtml(item.answer)}</p>${item.comment?`<p><strong>Comment:</strong> ${escapeHtml(item.comment)}</p>`:''}</article>`).join(''):'<div class="empty">No student feedback has been submitted.</div>';
    }catch(error){toast(error.message)}
  }

  if(page==='admin-grievances'){
    try{
      const items=await api.get('/admin/grievances');
      document.querySelector('#grievances').innerHTML=items.length?items.map(item=>`<article class="card"><div class="faq-item-top"><strong>${escapeHtml(item.subject)}</strong><label>Status <select data-grievance-status="${item.id}"><option value="received"${item.status==='received'?' selected':''}>Received</option><option value="in_review"${item.status==='in_review'?' selected':''}>In review</option><option value="resolved"${item.status==='resolved'?' selected':''}>Resolved</option><option value="closed"${item.status==='closed'?' selected':''}>Closed</option></select></label></div><p>${escapeHtml(item.details)}</p><p class="muted">${escapeHtml(item.student)} · ${escapeHtml(item.email)} · ${new Date(item.created_at).toLocaleString()}</p></article>`).join(''):'<div class="empty">No student concerns have been received.</div>';
      document.querySelector('#grievances').addEventListener('change',async event=>{
        const select=event.target.closest('select[data-grievance-status]');
        if(!select)return;
        try{await api.put(`/admin/grievances/${select.dataset.grievanceStatus}`,{status:select.value});toast('Concern status updated.')}
        catch(error){toast(error.message)}
      });
    }catch(error){toast(error.message)}
  }

  if(page==='admin-users'){
    const target=document.querySelector('#users');
    async function loadUsers(){
      const users=await api.get('/admin/users');
      target.innerHTML=users.map(user=>`<tr><td>${escapeHtml(user.name)}</td><td>${escapeHtml(user.email)}</td><td><label class="sr-only" for="role-${user.id}">Role for ${escapeHtml(user.name)}</label><select id="role-${user.id}" data-user-role="${user.id}"><option value="student"${user.role==='student'?' selected':''}>Student</option><option value="admin"${user.role==='admin'?' selected':''}>Admin</option></select></td><td>${user.is_active?'Active':'Disabled'}</td><td><button class="button button-quiet" data-save-role="${user.id}">Save role</button> <button class="button ${user.is_active?'danger':''}" data-user-status="${user.id}" data-active="${!user.is_active}">${user.is_active?'Disable':'Activate'}</button></td></tr>`).join('');
    }
    target.addEventListener('click',async event=>{
      const roleButton=event.target.closest('button[data-save-role]');
      const statusButton=event.target.closest('button[data-user-status]');
      try{
        if(roleButton){
          const userId=roleButton.dataset.saveRole;
          const role=target.querySelector(`[data-user-role="${userId}"]`).value;
          await api.put(`/admin/users/${userId}/role`,{role});
          toast('User role updated.');
          await loadUsers();
        }else if(statusButton){
          await api.put(`/admin/users/${statusButton.dataset.userStatus}/status`,{is_active:statusButton.dataset.active==='true'});
          toast('Account status updated.');
          await loadUsers();
        }
      }catch(error){toast(error.message)}
    });
    try{await loadUsers()}catch(error){toast(error.message)}
  }
}
