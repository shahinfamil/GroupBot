const API='/api/v1';
let token=localStorage.getItem('panel_token');
let selectedChat=null;
let extractionPollTimer=null;

const $=(q)=>document.querySelector(q);

async function api(path,options={}){
  const headers={'Content-Type':'application/json',...(options.headers||{})};
  if(token) headers.Authorization=`Bearer ${token}`;
  const res=await fetch(API+path,{...options,headers});
  if(res.status===401){logout();throw new Error('نشست شما منقضی شده است');}
  if(!res.ok){const body=await res.json().catch(()=>({detail:res.statusText}));throw new Error(body.detail||'خطا در ارتباط با سرور');}
  return res.status===204?null:res.json();
}

function logout(){token=null;localStorage.removeItem('panel_token');$('#app').classList.add('hidden');$('#login-view').classList.remove('hidden');}

$('#login-form').addEventListener('submit',async(e)=>{
  e.preventEvent?.();
  e.preventDefault();
  const data=Object.fromEntries(new FormData(e.currentTarget));
  $('#login-error').textContent='';
  try{const result=await api('/auth/login',{method:'POST',body:JSON.stringify(data)});token=result.access_token;localStorage.setItem('panel_token',token);showApp();}
  catch(err){$('#login-error').textContent=err.message;}
});
$('#logout').onclick=logout;

function showApp(){
  $('#login-view').classList.add('hidden');$('#app').classList.remove('hidden');loadGroups();
}

async function loadGroups(){
  const grid=$('#groups-grid');grid.innerHTML='<div class="empty">در حال دریافت گروه‌ها...</div>';
  try{
    const groups=await api('/groups/');
    renderGroups(groups);
  }catch(err){grid.innerHTML=`<div class="empty">${err.message}</div>`;}
}

const categories = {
  welcome: [
    ['welcome_enabled','خوش‌آمدگویی','ارسال پیام هنگام عضویت کاربر جدید','toggle'],
    ['welcome_message','متن خوش‌آمدگویی','متغیرها: {name}، {username}، {id}، {group_name}، {date}، {time}، {datetime}، {member_count}','textarea'],
    ['welcome_delete_after','حذف خودکار پیام خوش‌آمدگویی','برحسب ثانیه؛ عدد ۰ یعنی حذف نشود','number'],
    ['goodbye_enabled','خداحافظی','ارسال پیام هنگام خروج کاربر از گروه','toggle'],
    ['goodbye_message','متن خداحافظی','متن دلخواه پیام خروج ممبر','textarea']
  ],
  security: [
    ['antispam_enabled','ضداسپم','فعال‌سازی محافظت عمومی گروه','toggle'],
    ['antiflood_enabled','ضدفلود','محدود کردن ارسال پیام‌های پشت سرهم','toggle'],
    ['antiflood_limit','حد پیام','تعداد پیام مجاز','number'],
    ['antiflood_interval','بازه زمانی','مدت بررسی فلود برحسب ثانیه','number']
  ],
  
locks: [
    ['__sec_lock__', 'قفل محتوا', 'محدودیت با مجوز تلگرام — عضو عادی دیگر نمی‌تواند بفرستد', 'section'],
    ['lock_all', 'قفل گروه', 'بستن ارسال برای اعضای عادی', 'toggle'],
    ['lock_photos', 'عکس', 'بستن ارسال عکس', 'toggle'],
    ['lock_videos', 'ویدیو', 'بستن ارسال ویدیو', 'toggle'],
    ['lock_voices', 'ویس', 'بستن پیام صوتی', 'toggle'],
    ['lock_music', 'آهنگ', 'بستن موزیک', 'toggle'],
    ['lock_documents', 'فایل', 'بستن ارسال فایل', 'toggle'],
    ['lock_gifs', 'گیف', 'بستن گیف (در تلگرام استیکر هم بسته می‌شود)', 'toggle'],
    ['lock_polls', 'نظر‌سنجی', 'بستن نظرسنجی', 'toggle'],
    ['lock_reactions', 'ری‌اکشن', 'بستن ری‌اکشن اعضا', 'toggle'],
    ['lock_inline', 'اینلاین', 'بستن پیام اینلاین', 'toggle'],
    ['lock_links', 'لینک', 'پاک‌کردن متن لینک + بستن پیش‌نمایش', 'toggle'],

    ['__sec_delete__', 'پاک‌کردن محتوا', 'تلگرام مجوز جدا ندارد — ربات پیام را پاک می‌کند', 'section'],
    ['lock_forwards', 'فوروارد', 'پاک‌کردن پیام فورواردشده', 'toggle'],
    ['lock_locations', 'لوکیشن', 'پاک‌کردن موقعیت مکانی', 'toggle'],
    ['lock_games', 'بازی', 'پاک‌کردن بازی تلگرامی', 'toggle'],
    ['lock_ids', 'آیدی', 'پاک‌کردن پیام دارای شناسه عددی، یوزرنیم @ یا منشن کاربر', 'toggle'],
  ],

  warnings: [
    ['warn_enabled','سیستم اخطار','فعال‌سازی اخطاردهی به اعضا','toggle'],
    ['warn_limit','حد اخطار','بین ۱ تا ۲۰ اخطار','number'],
    ['reply_commands_enabled','دستورات ریپلای','فعال‌سازی اخطار و تنبیه با ریپلای روی پیام کاربر','toggle'],
    ['reply_warn_command','عبارت اخطار','عبارت سفارشی دستور اخطار','text'],
    ['reply_mute_command','عبارت سکوت','عبارت سفارشی دستور سکوت','text'],
    ['reply_unmute_command','عبارت رفع سکوت','عبارت سفارشی دستور رفع سکوت','text'],
    ['reply_kick_command','عبارت اخراج','عبارت سفارشی دستور اخراج','text'],
    ['reply_ban_command','عبارت‌های مسدودسازی','هر عبارت در یک خط؛ مثال: بن\nسیک\nban','textarea'],
    ['reply_unban_command','عبارت رفع مسدودی','عبارت سفارشی دستور رفع مسدودی','text'],
    ['reply_warn_message','پیام اخطار','متغیرهای قابل‌استفاده: {mention}, {warn_count}, {warn_limit}, {reason}','textarea'],
    ['reply_mute_message','پیام سکوت دستی','متغیرهای قابل‌استفاده: {mention}, {reason}, {duration}, {duration_minutes}','textarea'],
    ['antiflood_mute_message','پیام سکوت به دلیل فلود','متغیرهای قابل‌استفاده: {mention}, {reason}, {duration}, {duration_minutes}','textarea'],
    ['reply_unmute_message','پیام رفع سکوت','متغیرهای قابل‌استفاده: {mention}, {reason}','textarea'],
    ['reply_kick_message','پیام اخراج','متغیرهای قابل‌استفاده: {mention}, {reason}','textarea'],
    ['reply_ban_message','پیام بن','متغیرهای قابل‌استفاده: {mention}, {reason}','textarea'],
    ['reply_unban_message','پیام رفع مسدودی','متغیرهای قابل‌استفاده: {mention}, {reason}','textarea'],
    ['reply_pardon_message','پیام بخشش اخطار','متغیرهای قابل‌استفاده: {mention}, {reason}','textarea']
  ],
  points: [
    ['points_enabled','سیستم امتیاز','فعال‌سازی امتیاز، سطح و رتبه‌بندی اعضا','toggle'],
    ['daily_points_enabled','امتیاز عبارت‌ها','امتیاز با گفتن هر یک از عبارت‌های مشخص‌شده','toggle'],
    ['daily_points_phrases','لیست عبارات و امتیازها','هر عبارت در یک خط و امتیاز بعد از | — مثال: امتیاز روزانه|10','textarea'],
    ['daily_points_reset_hours','بازه دریافت مجدد','پس از چند ساعت هر عبارت دوباره امتیاز بدهد','number'],
    ['daily_points_reward_message','پیام دریافت امتیاز','متغیرها: {amount}، {points}، {phrase}','textarea'],
    ['manual_points_message','پیام تغییر دستی امتیاز','متغیرها: {name}، {amount}، {points}، {action}','textarea'],
    ['manual_points_admin_ids','ادمین‌های مجاز امتیازدهی','فقط ادمین‌های انتخاب‌شده می‌توانند با ریپلای و عدد مثبت/منفی امتیاز را تغییر دهند. اگر هیچ‌کس انتخاب نشود، همه ادمین‌ها مجازند.','admin-selector'],
    ['level_editor','نام‌ها و آستانه‌های سطح‌ها','جدول زیر را پر کنید؛ آستانه‌ها بر اساس نمره کل و از ۰ تا حداکثر نمره تنظیم می‌شوند','level-editor'],
    ['level_max_score','حداکثر نمره کل','بیشترین نمره قابل دریافت؛ مثال 1000','number'],
    ['level_points_cap','سقف امتیاز','برای دریافت امتیاز کامل؛ مثال 1000','number'],
    ['level_messages_cap','سقف تعداد پیام','برای دریافت امتیاز کامل پیام؛ مثال 50000','number'],
    ['level_points_weight','وزن امتیاز','درصد تأثیر امتیاز؛ وزن پیام خودکار 100 منهای این مقدار است','number'],
    ['points_leaderboard_template','قالب لیدربورد امتیاز','متغیر قابل‌استفاده: {leaderboard}','textarea'],
    ['group_leaderboard_template','قالب لیدربورد فعالیت','متغیر قابل‌استفاده: {leaderboard}','textarea'],
  ],
  custom: [
    ['custom_replies_enabled','پاسخ‌های سفارشی','فعال‌سازی پاسخ به کلمات و عبارت‌های تعیین‌شده','toggle'],
    ['custom_replies_prefix_match','تطبیق پیشوندی','فقط وقتی پیام با یکی از عبارت‌های محرک شروع شود پاسخ بده؛ در حالت خاموش، عبارت در هر جای پیام پیدا شود کافی است','toggle'],
    ['custom_replies_editor','قوانین پاسخ سفارشی','متغیرها: {tag} تگ فرستنده، {target_tag} تگ فرد ریپلای‌شده، {name} نام، {username} یوزرنیم، {id} آیدی','custom-replies']
  ],
  ai: [
    ['ai_enabled', 'فعال‌سازی هوش مصنوعی', 'چت با Gemini از طریق ربات', 'toggle'],
    ['ai_group_enabled', 'فعال در گروه', 'اگر خاموش باشد فقط در چت خصوصی با ربات کار می‌کند', 'toggle'],
    ['ai_only_reply', 'فقط با ریپلای روی ربات', 'در گروه فقط وقتی روی پیام ربات ریپلای شود جواب می‌دهد', 'toggle'],
    ['ai_daily_limit', 'سقف روزانه هر کاربر', 'تعداد پیام AI مجاز در هر روز (۱ تا ۵۰۰)', 'number'],
    ['ai_trigger_prefix', 'پیشوند دستور', 'مثلاً: هوشمند — کاربر بنویسد: هوشمند سوال من', 'text'],
    ['ai_system_prompt', 'دستور سیستم (شخصیت ربات)', 'توضیح بده ربات چطور جواب بدهد', 'textarea'],
    ['ai_quota_message', 'پیام اتمام کوپن', 'وقتی سقف تمام شود. متغیر: {reset_time}', 'textarea'],
    ['ai_error_message', 'پیام خطای عمومی', 'وقتی API یا شبکه خطا بدهد', 'textarea'],
    ['ai_rate_limit_message', 'پیام پر شدن سهمیه Gemini', 'خطای 429 از سمت گوگل', 'textarea'],
    ['research_credits_enabled', 'کردیت تحقیق', 'محدود کردن تحقیق عمیق با کردیت روزانه و تبدیل امتیاز', 'toggle'],
    ['research_daily_free', 'کردیت رایگان روزانه تحقیق', 'مثلاً ۵ — فقط برای /research و «تحقیق کن»', 'number'],
    ['research_points_per_credit', 'امتیاز لازم برای ۱ کردیت', 'مثلاً ۱۰ امتیاز = ۱ کردیت تحقیق', 'number'],
    ['research_no_credit_message', 'پیام تمام شدن کردیت تحقیق', 'متغیرها: {free_left} {free_daily} {credits} {points_per_credit}', 'textarea'],
    ['research_convert_message', 'پیام تبدیل امتیاز به کردیت', 'متغیرها: {credits} {points_spent} {points} {total_credits}', 'textarea'],
    ['research_balance_message', 'پیام وضعیت کردیت', 'وقتی کاربر بنویسد کردیت. متغیرها: {free_left} {free_daily} {free_used} {credits} {total} {points_per_credit}', 'textarea'],
  ],
};

function switchView(view){
  document.querySelectorAll('.nav-item').forEach(n=>n.classList.toggle('active',n.dataset.view===view));
  document.querySelectorAll('.view').forEach(v=>v.classList.remove('active'));
  document.querySelector('#'+view+'-view')?.classList.add('active');
  const titles={groups:'گروه‌های فعال',settings:'تنظیمات گروه',members:'اعضای گروه'};
  document.querySelector('#page-title').textContent=titles[view]||'داشبورد';
  if(view==='members') loadMembers();
}

document.querySelectorAll('.nav-item').forEach(btn=>btn.onclick=()=>switchView(btn.dataset.view));
document.querySelector('#choose-group')?.addEventListener('click',()=>switchView('groups'));

document.querySelectorAll('.settings-tab').forEach(tab=>tab.onclick=()=>{
  document.querySelectorAll('.settings-tab').forEach(t=>t.classList.remove('active')); tab.classList.add('active');
  renderCategory(tab.dataset.tab, window.__groupSettings || {});
});

async function openGroup(chatId){
  selectedChat=Number(chatId);
  clearTimeout(extractionPollTimer);
  try{
    const group=await api('/groups/'+selectedChat);
    window.__groupSettings=group.settings||{};
    window.__groupAdminsError='';
    try{window.__groupAdmins=await api('/groups/'+selectedChat+'/administrators');}
    catch(err){window.__groupAdmins=null;window.__groupAdminsError=err.message;}
    document.querySelector('#selected-title').textContent=group.title;
    document.querySelector('#members-title').textContent='اعضای '+group.title;
    document.querySelector('#selected-avatar').textContent=(group.title||'گ').trim().charAt(0);
    document.querySelector('#no-group').classList.add('hidden');
    document.querySelector('#settings-form').classList.remove('hidden');
    switchView('settings');
    document.querySelectorAll('.settings-tab').forEach(t=>t.classList.toggle('active',t.dataset.tab==='welcome'));
    renderCategory('welcome',window.__groupSettings);
    refreshJoinDateExtractionStatus();
  }catch(err){showToast(err.message,'error');}
}

const extractionPersianDigits=value=>String(value).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[Number(d)]);

function renderJoinDateExtractionStatus(status){
  const card=document.querySelector('.extraction-card');
  const button=document.querySelector('#start-extraction');
  const state=document.querySelector('#extraction-status');
  const label=document.querySelector('#extraction-progress-label');
  const value=document.querySelector('#extraction-progress-value');
  const detail=document.querySelector('#extraction-progress-detail');
  const track=document.querySelector('#extraction-progress-track');
  const fill=document.querySelector('#extraction-progress-fill');
  if(!button||!state||!label||!value||!detail||!track||!fill)return;

  const progress=Math.max(0,Math.min(100,Number(status.progress)||0));
  const busy=['queued','running'].includes(status.status);
  card?.classList.toggle('is-running',busy);
  const total=Number(status.total);
  const scanned=Number(status.scanned)||0;
  button.disabled=busy;
  button.textContent=busy?'استخراج در حال انجام...':status.status==='completed'?'بررسی و استخراج مجدد':status.status==='partial'?'تلاش مجدد برای تاریخ‌های نامشخص':'شروع استخراج';
  state.className=`extraction-status ${status.status||'idle'}`;
  const states={idle:'آماده اجرا',queued:'در صف اجرا',running:'در حال استخراج',completed:'کامل‌شده',partial:'استخراج ناقص',failed:'ناموفق'};
  state.textContent=states[status.status]||'وضعیت نامشخص';
  label.textContent=states[status.status]||'آماده';
  value.textContent=`${extractionPersianDigits(progress)}٪`;
  fill.style.width=`${progress}%`;
  track.setAttribute('aria-valuenow',String(progress));
  if(status.status==='failed'){
    detail.textContent=status.error||'استخراج ناموفق بود. می‌توانید دوباره تلاش کنید.';
  }else if(Number.isFinite(total)&&total>0){
    detail.textContent=`${extractionPersianDigits(scanned)} از ${extractionPersianDigits(total)} عضو بررسی شد · ${extractionPersianDigits(status.updated_members||0)} تاریخ ثبت شد`;
  }else if(status.status==='completed'){
    detail.textContent=`استخراج کامل شد · ${extractionPersianDigits(status.updated_members||0)} تاریخ عضویت ثبت شد`;
  }else if(status.status==='partial'){
    detail.textContent=`${extractionPersianDigits(status.updated_members||0)} تاریخ ثبت شد · تاریخ ${extractionPersianDigits(status.unresolved_members||0)} عضو فعال از تلگرام قابل دریافت نبود`;
  }else if(status.status==='queued'){
    detail.textContent='درخواست ثبت شد و به‌زودی توسط یوزربات شروع می‌شود.';
  }else if(status.status==='running'){
    detail.textContent=`${extractionPersianDigits(scanned)} عضو بررسی شده؛ در انتظار دریافت تعداد کل از تلگرام...`;
  }else{
    detail.textContent='با شروع، وضعیت استخراج در همین پنل به‌روزرسانی می‌شود.';
  }
}

async function refreshJoinDateExtractionStatus(){
  if(!selectedChat)return;
  const chatId=Number(selectedChat);
  clearTimeout(extractionPollTimer);
  try{
    const status=await api(`/groups/${chatId}/join-date-extraction`);
    if(Number(selectedChat)!==chatId)return;
    renderJoinDateExtractionStatus(status);
    if(['queued','running'].includes(status.status)){
      extractionPollTimer=setTimeout(refreshJoinDateExtractionStatus,1800);
    }
  }catch(err){
    const state=document.querySelector('#extraction-status');
    const detail=document.querySelector('#extraction-progress-detail');
    if(state)state.textContent='وضعیت در دسترس نیست';
    if(detail)detail.textContent=err.message;
  }
}

document.querySelector('#start-extraction')?.addEventListener('click',async(event)=>{
  if(!selectedChat)return;
  const button=event.currentTarget;
  button.disabled=true;
  button.textContent='در حال ثبت درخواست...';
  try{
    const force=document.querySelector('#extraction-status')?.textContent==='کامل‌شده';
    const status=await api(`/groups/${selectedChat}/join-date-extraction${force?'?force=true':''}`,{method:'POST'});
    renderJoinDateExtractionStatus(status);
    if(['queued','running'].includes(status.status))refreshJoinDateExtractionStatus();
    else showToast(status.status==='completed'?'استخراج قبلاً کامل شده است.':'درخواست استخراج ثبت شد.');
  }catch(err){
    button.disabled=false;
    button.textContent='شروع استخراج';
    showToast(err.message,'error');
  }
});

function renderCategory(category,s){
  const items=categories[category]||[];
  const title=document.querySelector(`[data-tab="${category}"] strong`)?.textContent||'';
  document.querySelector('#settings-content').innerHTML=`<div class="category-head"><div><span>پیکربندی</span><h3>${title}</h3></div></div><div class="settings-grid"></div>`;
  const grid=document.querySelector('#settings-content .settings-grid');
  grid.innerHTML=items.map(([key,label,description,type,options])=>{
    const value=s[key];
    if(type==='section'){
      return `<div class="settings-section-title wide">
        <strong>${label}</strong>
        <p>${description||''}</p>
      </div>`;
    }
    if(type==='toggle')return `<div class="setting-card toggle-card"><div><strong>${label}</strong><p>${description}</p></div><label class="switch"><input name="${key}" type="checkbox" ${value?'checked':''}><span></span></label></div>`;
    if(type==='textarea')return `<div class="setting-card wide"><label><strong>${label}</strong><p>${description}</p><textarea name="${key}" rows="4">${escapeHtml(value||'')}</textarea></label></div>`;
    if(type==='select')return `<div class="setting-card"><label><strong>${label}</strong><p>${description}</p><select name="${key}">${options.map(([v,l])=>`<option value="${v}" ${value===v?'selected':''}>${l}</option>`).join('')}</select></label></div>`;
    if(type==='admin-selector'){
      const selected=new Set((Array.isArray(value)?value:[]).map(String));
      if(!Array.isArray(window.__groupAdmins))return `<div class="setting-card wide admin-selector" data-admin-selector-ready="false"><strong>${label}</strong><p>${description}</p><div class="admin-selector-empty">${escapeHtml(window.__groupAdminsError||'فهرست ادمین‌ها در دسترس نیست.')}</div></div>`;
      const admins=[...window.__groupAdmins];
      selected.forEach(id=>{if(!admins.some(admin=>String(admin.telegram_id)===id))admins.push({telegram_id:id,first_name:'ادمین حذف‌شده یا خارج‌شده',last_name:'',username:null});});
      const options=admins.map(admin=>{
        const id=String(admin.telegram_id);
        const name=[admin.first_name,admin.last_name].filter(Boolean).join(' ')||(admin.username?`@${admin.username}`:'ادمین');
        const badge=admin.is_creator?'صاحب گروه':'ادمین';
        return `<label class="admin-selector-option"><input type="checkbox" data-admin-id="${escapeHtml(id)}" ${selected.has(id)?'checked':''}><span><strong>${escapeHtml(name)}</strong><small>${badge}${admin.username?' · @'+escapeHtml(admin.username):''} · ${escapeHtml(id)}</small></span></label>`;
      }).join('');
      return `<div class="setting-card wide admin-selector" data-admin-selector-ready="true"><strong>${label}</strong><p>${description}</p><div class="admin-selector-list">${options||'<div class="admin-selector-empty">ادمینی برای این گروه پیدا نشد.</div>'}</div></div>`;
    }
    if(type==='custom-replies'){
      let rules=[];
      try{rules=JSON.parse(s.custom_replies||'[]')}catch(_){rules=[]}
      if(!Array.isArray(rules))rules=[];
      if(!rules.length)rules=[{triggers:'',reply:'',require_reply:false,reaction:''}];
      const rows=rules.map((rule)=>`<article class="custom-reply-row">
        <div class="custom-reply-grid">
          <label><strong>کلمات یا عبارت‌ها</strong><textarea class="custom-triggers" rows="2" placeholder="سلام\nدرود">${escapeHtml(rule.triggers||'')}</textarea><small>هر کلمه در یک خط</small></label>
          <label><strong>پاسخ ربات</strong><textarea class="custom-answer" rows="2" placeholder="پیام پاسخ">${escapeHtml(rule.reply||'')}</textarea></label>
          <label><strong>ری‌اکشن دلخواه</strong><input class="custom-reaction" value="${escapeHtml(rule.reaction||'')}" placeholder="مثلاً ❤️ یا 👍"></label>
          <label class="custom-check"><input class="custom-require-reply" type="checkbox" ${rule.require_reply?'checked':''}><span>فقط وقتی روی ربات ریپلای شده پاسخ بده</span></label>
        </div>
        <button type="button" class="remove-custom-reply" title="حذف قانون">×</button>
      </article>`).join('');
      return `<div class="setting-card wide custom-replies-card"><div class="custom-replies-head"><strong>${label}</strong><button type="button" id="add-custom-reply">+ افزودن قانون</button></div><p>${description}</p><div class="custom-replies-wrap">${rows}</div><input type="hidden" name="custom_replies"></div>`;
    }
    if(type==='level-editor'){
      const names=(s.level_names || 'تازه وارد,اشرار,شر اعظم,تابو شکن,عاصی,رادیکال,فامیل,ساواکی').split(',').map(v=>v.trim()).filter(Boolean);
      const maxScoreInput=Number(s.level_max_score||1000);
      const thresholds=(s.level_thresholds || '0,125,250,375,500,625,750,1000').split(',').map(v=>Number(v.trim())).filter(v=>Number.isFinite(v));
      const count=Math.max(names.length,thresholds.length);
      const palette=['#7c6ef0','#8d62d9','#b56ca7','#e16f78','#ef9168','#d6a33b','#5ba488','#4b91bd','#6f7bce','#9c65b7'];
      const rows=Array.from({length:count},(_,i)=>{
        const threshold=thresholds[i] ?? (i===0?0:i*125);
        const next=thresholds[i+1];
        const progress=thresholds.length>1?Math.round(threshold/maxScoreInput*100):0;
        return `<article class="level-row" data-level-index="${i}" style="--level-color:${palette[i%palette.length]}">
          <div class="level-position"><span>${i+1}</span></div>
          <div class="level-main"><label>نام سطح</label><input class="level-name" value="${escapeHtml(names[i] || '')}" placeholder="نام سطح"></div>
          <div class="level-score"><label>آستانه نمره</label><div class="score-input"><input class="level-threshold" type="number" min="0" max="${maxScoreInput}" value="${threshold}"><span>/ ${maxScoreInput}</span></div></div>
          <div class="level-progress"><div class="level-progress-head"><span>پیشرفت سطح</span><strong>${progress}%</strong></div><div class="level-progress-track"><span style="width:${progress}%"></span></div><small>${next?'تا سطح بعدی '+(next-threshold)+' نمره':'آخرین سطح سیستم'}</small></div>
          <button type="button" class="remove-level-row" title="حذف سطح">×</button>
        </article>`;
      }).join('');
      return `<div class="setting-card wide level-editor-card">
        <div class="level-editor-head"><strong>${label}</strong><button type="button" id="add-level-row">+ افزودن سطح</button></div>
        <p>${description}</p>
        <div class="level-formula"><span>فرمول نمره ترکیبی</span><strong>۵۰٪ امتیاز تا 1000 امتیاز + ۵۰٪ پیام تا 50000 پیام</strong></div>
        <div class="level-table-wrap">${rows}</div>
        <input type="hidden" name="level_names">
        <input type="hidden" name="level_thresholds">
      </div>`;
    }
    return `<div class="setting-card"><label><strong>${label}</strong><p>${description}</p><input name="${key}" type="${type==='number'?'number':'text'}" value="${escapeHtml(value??'')}" ${type==='number'?'min="0"':''}></label></div>`;
  }).join('');

  document.querySelectorAll('.level-name,.level-threshold').forEach(el=>el.addEventListener('input',syncLevelEditor));
  document.querySelector('#add-level-row')?.addEventListener('click',()=>{
    const wrap=document.querySelector('.level-table-wrap');
    if(!wrap)return;
    const rows=[...wrap.querySelectorAll('.level-row')];
    const maxScore=Number(document.querySelector('[name="level_max_score"]')?.value||1000);
    const thresholds=rows.map(row=>Number(row.querySelector('.level-threshold')?.value||0));
    const lastThreshold=thresholds.length?thresholds[thresholds.length-1]:0;
    const step=Math.max(1,Math.round(maxScore/8));
    const nextThreshold=lastThreshold>=maxScore?Math.max(0,maxScore-1):Math.min(maxScore,lastThreshold+step);
    if(thresholds.includes(nextThreshold)){showToast('آستانه جدید باید از سطح قبلی بزرگ‌تر باشد','error');return;}
    const index=rows.length;
    const color=['#7c6ef0','#8d62d9','#b56ca7','#e16f78','#ef9168','#d6a33b','#5ba488','#4b91bd','#6f7bce','#9c65b7'][index%10];
    wrap.insertAdjacentHTML('beforeend',`<article class="level-row" data-level-index="${index}" style="--level-color:${color}"><div class="level-position"><span>${index+1}</span></div><div class="level-main"><label>نام سطح</label><input class="level-name" value="سطح جدید" placeholder="نام سطح"></div><div class="level-score"><label>آستانه نمره</label><div class="score-input"><input class="level-threshold" type="number" min="0" max="${maxScore}" value="${nextThreshold}"><span>/ ${maxScore}</span></div></div><div class="level-progress"><div class="level-progress-head"><span>پیشرفت سطح</span><strong>0%</strong></div><div class="level-progress-track"><span style="width:0%"></span></div><small>سطح جدید</small></div><button type="button" class="remove-level-row" title="حذف سطح">×</button></article>`);
    syncLevelEditor();
  });
  document.querySelector('.level-editor-card')?.addEventListener('input',event=>{if(event.target.matches('.level-name,.level-threshold'))syncLevelEditor();});
  document.querySelector('.level-editor-card')?.addEventListener('click',event=>{
    const button=event.target.closest('.remove-level-row');
    if(!button)return;
    const wrap=document.querySelector('.level-table-wrap');
    if(wrap.querySelectorAll('.level-row').length<=2){showToast('حداقل دو سطح باید باقی بماند','error');return;}
    button.closest('.level-row')?.remove();
    wrap.querySelectorAll('.level-row').forEach((row,rowIndex)=>{row.dataset.levelIndex=String(rowIndex);row.querySelector('.level-position span').textContent=String(rowIndex+1);});
    syncLevelEditor();
  });
  syncLevelEditor();

  document.querySelectorAll('.remove-level-row').forEach(button=>button.addEventListener('click',()=>{
    const rows=document.querySelectorAll('.level-row');
    if(rows.length<=2){showToast('حداقل دو سطح باید باقی بماند','error');return;}
    button.closest('.level-row')?.remove();
    document.querySelectorAll('.level-row').forEach((row,index)=>row.querySelector('.level-position span').textContent=index+1);
    syncLevelEditor();
  }));
}

function renderGroups(groups){
  const query=$('#search').value.trim().toLowerCase();
  const filtered=groups.filter(g=>`${g.title} ${g.chat_id} ${g.username||''}`.toLowerCase().includes(query));
  $('#group-count').textContent=groups.length;
  $('#active-count').textContent=groups.filter(g=>g.is_active).length;
  $('#groups-grid').innerHTML=filtered.length?filtered.map(g=>`
    <article class="group-card" data-chat="${g.chat_id}">
      <div class="group-card-top"><div class="group-avatar">${escapeHtml((g.title||'گ').trim().charAt(0))}</div><span class="status-pill">فعال</span></div>
      <h3>${escapeHtml(g.title)}</h3><p>${g.username?'@'+escapeHtml(g.username):'گروه تلگرامی'}</p>
      <div class="group-meta"><span>شناسه: ${g.chat_id}</span><button type="button">تنظیمات ←</button></div>
    </article>`).join(''):'<div class="empty-state full-width"><div class="empty-icon">⌕</div><h2>گروهی پیدا نشد</h2><p>عبارت جستجو را تغییر دهید یا گروه را با /sync همگام کنید.</p></div>';
  document.querySelectorAll('.group-card').forEach(card=>card.onclick=()=>openGroup(card.dataset.chat));
}

function showToast(message,type='success'){
  const toast=$('#toast'); toast.textContent=message; toast.className=`toast visible ${type}`;
  clearTimeout(window.__toastTimer); window.__toastTimer=setTimeout(()=>toast.className='toast',2800);
}

$('#settings-form')?.addEventListener('submit',async(e)=>{
  e.preventDefault();
  const payload={};
  [...e.currentTarget.elements].forEach(el=>{
    if(!el.name) return;
    if(el.type==='checkbox')payload[el.name]=el.checked;
    else if(el.type==='number')payload[el.name]=Number(el.value);
    else payload[el.name]=el.value;
  });

  const adminSelector=document.querySelector('.admin-selector');
  if(adminSelector?.dataset.adminSelectorReady==='true'){
    payload.manual_points_admin_ids=[...adminSelector.querySelectorAll('[data-admin-id]:checked')].map(input=>Number(input.dataset.adminId));
  }

  if(document.querySelector('.custom-replies-card')){
    const customCard=document.querySelector('.custom-replies-card');
    const rules=[...customCard.querySelectorAll('.custom-reply-row')].map(row=>({triggers:row.querySelector('.custom-triggers')?.value||'',reply:row.querySelector('.custom-answer')?.value||'',require_reply:!!row.querySelector('.custom-require-reply')?.checked,reaction:row.querySelector('.custom-reaction')?.value.trim()||''})).filter(rule=>rule.triggers.trim()&&(rule.reply.trim()||rule.reaction.trim()));
    payload.custom_replies=JSON.stringify(rules);
  }

  if(document.querySelector('.level-editor-card')){
    syncLevelEditor();
    payload.level_names=document.querySelector('[name="level_names"]')?.value || '';
    payload.level_thresholds=document.querySelector('[name="level_thresholds"]')?.value || '';
    const levelNames=payload.level_names.split(',').map(v=>v.trim()).filter(Boolean);
    const levelThresholds=payload.level_thresholds.split(',').map(v=>Number(v)).filter(v=>Number.isFinite(v));
    if(levelNames.length<2||levelNames.length!==levelThresholds.length){showToast('نام‌ها و آستانه‌ها باید هم‌تعداد و حداقل ۲ سطح باشند','error');return;}
    const maxScore=Number(payload.level_max_score||1000);
    const pointsWeight=Number(payload.level_points_weight||50);
    if(levelThresholds.some(v=>v<0||v>maxScore)||levelThresholds.some((v,i)=>i>0&&v<=levelThresholds[i-1])){showToast(`آستانه‌ها باید از ۰ تا ${maxScore} و به‌ترتیب صعودی باشند`,'error');return;}
    if(pointsWeight<1||pointsWeight>99){showToast('وزن امتیاز باید بین ۱ تا ۹۹ باشد','error');return;}
  }

  const saveButton=e.currentTarget.querySelector('[type="submit"]');
  saveButton.disabled=true; saveButton.textContent='در حال ذخیره...';
  try{
    const result=await api('/groups/'+selectedChat+'/settings',{method:'PATCH',body:JSON.stringify(payload)});
    const refreshed=await api('/groups/'+selectedChat);
    window.__groupSettings=refreshed.settings||{};
    showToast(result.message||'تنظیمات با موفقیت ذخیره شد.');
  }catch(err){showToast(err.message,'error');}
  finally{saveButton.disabled=false;saveButton.textContent='ذخیره تغییرات';}
});

$('#search').oninput=()=>loadGroups();$('#refresh').onclick=loadGroups;

let membersCache = [];

async function loadMembers(){
  if(!selectedChat){
    document.querySelector('#no-member-group').classList.remove('hidden');
    document.querySelector('#members-panel').classList.add('hidden');
    return;
  }
  document.querySelector('#no-member-group').classList.add('hidden');
  document.querySelector('#members-panel').classList.remove('hidden');
  document.querySelector('#members-table-body').innerHTML='<tr><td colspan="8"><div class="table-empty">در حال دریافت اعضا...</div></td></tr>';
  try{
    membersCache=await api('/members/'+selectedChat);
    renderMembers(membersCache);
  }catch(err){showToast(err.message,'error');}
}

function renderMembers(members){
  const query=(document.querySelector('#member-search')?.value||'').trim().toLowerCase();
  const roleFilter=document.querySelector('#role-filter')?.value||'';
  const statusFilter=document.querySelector('#status-filter')?.value||'';
  const pointsFilter=document.querySelector('#points-filter')?.value||'';
  let filtered=members.filter(m=>{
    const haystack=`${m.first_name||''} ${m.last_name||''} ${m.username||''} ${m.member_tag||''} ${m.telegram_id}`.toLowerCase();
    const deletedName=(m.first_name||"").trim().toLowerCase();
    const looksDeleted=m.deleted||["deleted account","deletedaccount","deleted user","حساب حذف‌شده","حساب حذف شده"].includes(deletedName);
    const visibleInAllStatuses=statusFilter||((m.status!=="left")&&!looksDeleted);
    return haystack.includes(query)&&visibleInAllStatuses&&(!roleFilter||m.role===roleFilter)&&(!statusFilter||m.status===statusFilter);
  });
  if(pointsFilter==='positive') filtered=filtered.filter(m=>(m.points||0)>0);
  if(pointsFilter==='zero') filtered=filtered.filter(m=>(m.points||0)<=0);
  if(pointsFilter==='top10') filtered=[...filtered].sort((a,b)=>((b.points||0)-(a.points||0))||((b.message_count||0)-(a.message_count||0))).slice(0,10);
  if(pointsFilter==='topmessages') filtered=[...filtered].sort((a,b)=>((b.message_count||0)-(a.message_count||0))||((b.points||0)-(a.points||0))).slice(0,10);
  document.querySelector('#member-count').textContent=toPersianNumber(filtered.length)+' عضو';
  const tbody=document.querySelector('#members-table-body');
  tbody.innerHTML=filtered.length?filtered.map(m=>{
    const name=[m.first_name,m.last_name].filter(Boolean).join(' ')||m.username||'کاربر';
    const statusLabel={active:'فعال',left:'خارج‌شده',muted:'سکوت',banned:'مسدود',kicked:'اخراج‌شده'}[m.status]||m.status;
    const joinDate=m.join_date_verified&&m.joined_at
      ? new Intl.DateTimeFormat('fa-IR-u-ca-persian',{year:'numeric',month:'short',day:'numeric',timeZone:'Asia/Tehran'}).format(new Date(m.joined_at))
      : 'نامشخص';
    const roleLabel={creator:'صاحب گروه',administrator:'ادمین',member:'عضو'}[m.role]||m.role;
    const isPrivileged=m.role==='creator'||m.role==='administrator';
    const muteAction=m.status==='muted'?`<button type="button" class="table-action" data-member-action="unmute" data-user="${m.telegram_id}">رفع سکوت</button>`:`<button type="button" class="table-action" data-member-action="mute" data-user="${m.telegram_id}">سکوت</button>`;
    const banAction=m.status==='banned'?`<button type="button" class="table-action success" data-member-action="unban" data-user="${m.telegram_id}">رفع مسدودسازی</button>`:`<button type="button" class="table-action danger" data-member-action="ban" data-user="${m.telegram_id}">مسدود</button>`;
    const pointsCell=`<div><strong>${toPersianNumber(m.points||0)} امتیاز</strong><br><span>${toPersianNumber(m.message_count||0)} پیام</span><br><span class="role-pill">${escapeHtml(m.level||'تازه‌وارد')}</span></div>`;
    const memberActions=isPrivileged?'':`<div class="table-actions">${muteAction}<button type="button" class="table-action" data-member-action="kick" data-user="${m.telegram_id}">اخراج</button>${banAction}</div>`;
    const tagCell=m.member_tag?`<span class="member-tag">🏷 ${escapeHtml(m.member_tag)}</span>`:'';
    const roleCell=`<span class="member-role role-pill ${m.role}">${roleLabel}</span>`;
    const statusCell=`<span class="member-inline-status member-status ${m.status}">${statusLabel}</span>`;
    const joinDateCell=`<span class="member-join-date ${m.join_date_verified?'verified':'unknown'}">${m.join_date_verified?'📅 '+escapeHtml(joinDate):'📅 نامشخص'}</span>`;
    const isMobile=window.matchMedia('(max-width: 900px)').matches;
    const warnButtons=`<span class="member-warn-buttons"><b>${toPersianNumber(m.warn_count||0)} اخطار</b><button type="button" title="برداشتن یک اخطار" data-member-action="unwarn" data-user="${m.telegram_id}" ${m.warn_count>0?'':'disabled'}>−</button><button type="button" title="پاک‌کردن همه اخطارها" data-member-action="clear-warns" data-user="${m.telegram_id}" ${m.warn_count>0?'':'disabled'}>×</button></span>`;
    const compactMeta=isMobile?`<span class="member-compact-meta"><code>${m.telegram_id}</code><b>${toPersianNumber(m.points||0)} امتیاز</b><b>${toPersianNumber(m.message_count||0)} پیام</b>${warnButtons}</span>`:'';
    const nameDetails=isMobile
      ? `<div class="member-name-line"><strong>${escapeHtml(name)}</strong>${roleCell}${statusCell}</div><span>${m.username?'@'+escapeHtml(m.username):'بدون یوزرنیم'}</span>${joinDateCell}${compactMeta}${tagCell}`
      : `<strong>${escapeHtml(name)}</strong><span>${m.username?'@'+escapeHtml(m.username):'بدون یوزرنیم'}</span>${tagCell}`;
    return `<tr><td><div class="member-table-user"><div class="member-avatar">${escapeHtml(name.charAt(0))}</div><div>${nameDetails}</div></div></td><td><code>${m.telegram_id}</code></td><td><span class="role-pill ${m.role}">${roleLabel}</span></td><td>${pointsCell}</td><td><div class="warn-counter"><b>${toPersianNumber(m.warn_count||0)}</b><button type="button" title="برداشتن یک اخطار" data-member-action="unwarn" data-user="${m.telegram_id}" ${m.warn_count>0?'':'disabled'}>−</button><button type="button" title="پاک‌کردن همه اخطارها" data-member-action="clear-warns" data-user="${m.telegram_id}" ${m.warn_count>0?'':'disabled'}>×</button></div></td><td><span class="member-status ${m.status}">${statusLabel}</span></td><td>${joinDateCell}</td><td>${memberActions}</td></tr>`;
  }).join(''):`<tr><td colspan="8"><div class="table-empty">عضوی مطابق فیلتر پیدا نشد.</div></td></tr>`;
}

function toPersianNumber(value){return String(value).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[Number(d)]);}

let pendingMuteUserId=null;

async function confirmMute(){
  if(!pendingMuteUserId) return;
  const timed=document.querySelector('input[name="mute-type"]:checked')?.value==='timed';
  let durationMinutes=null;
  if(timed){
    const value=Number(document.querySelector('#mute-duration-value').value||0);
    const unit=document.querySelector('#mute-duration-unit').value;
    durationMinutes=value*(unit==='day'?1440:unit==='hour'?60:1);
  }
  const reason=document.querySelector('#mute-reason').value.trim()||null;
  try{
    await api(`/members/${selectedChat}/${pendingMuteUserId}/mute`,{method:'POST',body:JSON.stringify({reason,duration_minutes:durationMinutes})});
    showToast(timed?'کاربر برای مدت مشخص سکوت شد.':'کاربر به صورت دائمی سکوت شد.');
    document.querySelector('#mute-modal').classList.add('hidden');
    pendingMuteUserId=null;
    await loadMembers();
  }catch(err){showToast(err.message,'error');}
}

let pendingAction=null;

const memberActionLabels={
  warn:'ثبت اخطار',unwarn:'برداشتن یک اخطار','clear-warns':'پاک‌کردن همه اخطارها',
  mute:'سکوت عضو',unmute:'رفع سکوت',kick:'اخراج عضو',ban:'مسدودسازی عضو',unban:'رفع مسدودی'
};

async function confirmMemberAction(){
  if(!pendingAction)return;
  const {userId,action}=pendingAction;
  const reason=document.querySelector('#action-reason').value.trim()||null;
  try{
    await api(`/members/${selectedChat}/${userId}/${action}`,{method:'POST',body:JSON.stringify({reason})});
    const messages={warn:'اخطار ثبت شد.',unwarn:'یک اخطار برداشته شد.',unmute:'سکوت عضو رفع شد.','clear-warns':'همه اخطارها پاک شد.',kick:'عضو اخراج شد.',ban:'عضو مسدود شد.',unban:'مسدودی عضو رفع شد.'};
    showToast(messages[action]||'عملیات با موفقیت انجام شد.');
    document.querySelector('#action-modal').classList.add('hidden');
    pendingAction=null;
    await loadMembers();
  }catch(err){showToast(err.message,'error');}
}

async function memberAction(userId,action){
  if(action==='mute'){
    pendingMuteUserId=userId;
    document.querySelector('#mute-modal').classList.remove('hidden');
    document.querySelector('#mute-reason').value='';
    return;
  }

  pendingAction={userId,action};
  document.querySelector('#action-modal-kicker').textContent='ثبت دلیل عملیات';
  document.querySelector('#action-modal-title').textContent=memberActionLabels[action]||'عملیات عضو';
  document.querySelector('#action-reason').value='';
  document.querySelector('#action-modal').classList.remove('hidden');
}

document.querySelector('#member-search')?.addEventListener('input',()=>renderMembers(membersCache));
document.querySelector('#role-filter')?.addEventListener('change',()=>renderMembers(membersCache));
document.querySelector('#status-filter')?.addEventListener('change',()=>renderMembers(membersCache));
document.querySelector('#points-filter')?.addEventListener('change',()=>renderMembers(membersCache));
document.querySelector('#refresh-members')?.addEventListener('click',loadMembers);
document.querySelector('#members-table-body')?.addEventListener('click',(event)=>{
  const button=event.target.closest('[data-member-action]');
  if(button) memberAction(button.dataset.user,button.dataset.memberAction);
});

document.querySelectorAll('input[name="mute-type"]').forEach(radio=>radio.addEventListener('change',()=>{
  document.querySelector('#mute-duration-fields').classList.toggle('hidden',radio.value==='permanent'||!radio.checked);
}));
document.querySelector('#mute-modal-confirm')?.addEventListener('click',confirmMute);
['mute-modal-close','mute-modal-cancel'].forEach(id=>document.querySelector('#'+id)?.addEventListener('click',()=>{
  document.querySelector('#mute-modal').classList.add('hidden');pendingMuteUserId=null;
}));

document.querySelector('#action-modal-confirm')?.addEventListener('click',confirmMemberAction);
['action-modal-close','action-modal-cancel'].forEach(id=>document.querySelector('#'+id)?.addEventListener('click',()=>{
  document.querySelector('#action-modal').classList.add('hidden');pendingAction=null;
}));

function escapeHtml(v){return String(v).replace(/[&<>\'\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\'':'&#39;','\"':'&quot;'}[c]));}

function syncLevelEditor(){
  const card=document.querySelector('.level-editor-card');
  if(!card)return;
  const names=[...card.querySelectorAll('.level-name')].map(el=>el.value.trim()).filter(Boolean);
  const thresholds=[...card.querySelectorAll('.level-threshold')].map(el=>Number(el.value)).filter(v=>Number.isFinite(v));
  card.querySelector('[name="level_names"]').value=names.join(',');
  card.querySelector('[name="level_thresholds"]').value=thresholds.join(',');
  const maxScore=Number(document.querySelector('[name="level_max_score"]')?.value||1000);
  const pointsCap=Number(document.querySelector('[name="level_points_cap"]')?.value||1000);
  const messagesCap=Number(document.querySelector('[name="level_messages_cap"]')?.value||50000);
  const pointsWeight=Number(document.querySelector('[name="level_points_weight"]')?.value||50);
  const formula=card.querySelector('.level-formula');
  if(formula)formula.innerHTML=`<span>فرمول نمره ترکیبی</span><strong>${pointsWeight}٪ امتیاز تا ${pointsCap} + ${100-pointsWeight}٪ پیام تا ${messagesCap} — کل تا ${maxScore}</strong>`;
  card.querySelectorAll('.level-row').forEach((row,index)=>{
    const threshold=Number(row.querySelector('.level-threshold')?.value||0);
    const next=thresholds[index+1];
    const progress=Math.round(maxScore>0?threshold/maxScore*100:0);
    const progressHead=row.querySelector('.level-progress-head strong');
    const progressTrack=row.querySelector('.level-progress-track span');
    const progressHint=row.querySelector('.level-progress small');
    if(progressHead)progressHead.textContent=`${progress}%`;
    if(progressTrack)progressTrack.style.width=`${progress}%`;
    if(progressHint)progressHint.textContent=next?`تا سطح بعدی ${Math.max(next-threshold,0)} نمره`:'آخرین سطح سیستم';
    const input=row.querySelector('.level-threshold');
    if(input)input.max=String(maxScore);
    const suffix=row.querySelector('.score-input span');
    if(suffix)suffix.textContent=`/ ${maxScore}`;
  });
}

function bindLevelEditor(){
  document.querySelectorAll('.level-name,.level-threshold').forEach(el=>el.addEventListener('input',syncLevelEditor));
}

const maxScoreField=document.querySelector('[name="level_max_score"]');
const pointsCapField=document.querySelector('[name="level_points_cap"]');
const messagesCapField=document.querySelector('[name="level_messages_cap"]');
const pointsWeightField=document.querySelector('[name="level_points_weight"]');
[pointsCapField,messagesCapField,pointsWeightField].forEach(field=>field?.addEventListener('input',syncLevelEditor));
syncLevelEditor();

const customCard=document.querySelector('.custom-replies-card');
  if(customCard){
    const syncCustomReplies=()=>{
      const rules=[...customCard.querySelectorAll('.custom-reply-row')].map(row=>({triggers:row.querySelector('.custom-triggers')?.value||'',reply:row.querySelector('.custom-answer')?.value||'',require_reply:!!row.querySelector('.custom-require-reply')?.checked,reaction:row.querySelector('.custom-reaction')?.value.trim()||''})).filter(rule=>rule.triggers.trim()&&(rule.reply.trim()||rule.reaction.trim()));
      customCard.querySelector('[name="custom_replies"]').value=JSON.stringify(rules);
    };
    document.querySelector('#add-custom-reply')?.addEventListener('click',()=>{const wrap=customCard.querySelector('.custom-replies-wrap');wrap.insertAdjacentHTML('beforeend',`<article class="custom-reply-row"><div class="custom-reply-grid"><label><strong>کلمات یا عبارت‌ها</strong><textarea class="custom-triggers" rows="2" placeholder="سلام\nدرود"></textarea><small>هر کلمه در یک خط</small></label><label><strong>پاسخ ربات</strong><textarea class="custom-answer" rows="2" placeholder="پیام پاسخ"></textarea></label><label><strong>ری‌اکشن دلخواه</strong><input class="custom-reaction" placeholder="مثلاً ❤️ یا 👍"></label><label class="custom-check"><input class="custom-require-reply" type="checkbox"><span>فقط وقتی روی ربات ریپلای شده پاسخ بده</span></label></div><button type="button" class="remove-custom-reply" title="حذف قانون">×</button></article>`);syncCustomReplies();});
    customCard.addEventListener('input',syncCustomReplies);customCard.addEventListener('change',syncCustomReplies);
    customCard.addEventListener('click',event=>{const button=event.target.closest('.remove-custom-reply');if(!button)return;button.closest('.custom-reply-row')?.remove();syncCustomReplies();});syncCustomReplies();
  }

document.addEventListener('input',event=>{if(event.target.matches('.custom-triggers,.custom-answer,.custom-reaction')){const card=document.querySelector('.custom-replies-card');if(!card)return;const rules=[...card.querySelectorAll('.custom-reply-row')].map(row=>({triggers:row.querySelector('.custom-triggers')?.value||'',reply:row.querySelector('.custom-answer')?.value||'',require_reply:!!row.querySelector('.custom-require-reply')?.checked,reaction:row.querySelector('.custom-reaction')?.value.trim()||''})).filter(rule=>rule.triggers.trim()&&(rule.reply.trim()||rule.reaction.trim()));card.querySelector('[name="custom_replies"]').value=JSON.stringify(rules)}});
document.addEventListener('change',event=>{if(event.target.matches('.custom-require-reply'))event.target.dispatchEvent(new Event('input',{bubbles:true}))});
document.addEventListener('click',event=>{if(event.target.closest('#add-custom-reply')){const card=document.querySelector('.custom-replies-card');const wrap=card?.querySelector('.custom-replies-wrap');if(!wrap)return;wrap.insertAdjacentHTML('beforeend',`<article class="custom-reply-row"><div class="custom-reply-grid"><label><strong>کلمات یا عبارت‌ها</strong><textarea class="custom-triggers" rows="2"></textarea><small>هر کلمه در یک خط</small></label><label><strong>پاسخ ربات</strong><textarea class="custom-answer" rows="2"></textarea></label><label><strong>ری‌اکشن دلخواه</strong><input class="custom-reaction" placeholder="مثلاً ❤️ یا 👍"></label><label class="custom-check"><input class="custom-require-reply" type="checkbox"><span>فقط وقتی روی ربات ریپلای شده پاسخ بده</span></label></div><button type="button" class="remove-custom-reply">×</button></article>`);}const remove=event.target.closest('.remove-custom-reply');if(remove){remove.closest('.custom-reply-row')?.remove();}});
async function bootstrapTelegramMiniApp(){
  const tg=window.Telegram?.WebApp;
  if(!tg?.initData) return false;
  token=null;
  localStorage.removeItem('panel_token');
  tg.ready();
  tg.expand();
  $('#login-view')?.classList.add('hidden');
  try{
    const result=await api('/auth/telegram',{method:'POST',body:JSON.stringify({init_data:tg.initData})});
    token=result.access_token;
    localStorage.setItem('panel_token',token);
    showApp();
    return true;
  }catch(err){
    $('#login-view')?.classList.remove('hidden');
    $('#login-error').textContent=err.message;
    return true;
  }
}

(async()=>{
  const isMiniApp=await bootstrapTelegramMiniApp();
  if(!isMiniApp&&token) showApp();
})();

const isTelegramMiniApp = Boolean(window.Telegram?.WebApp?.initData);
if (isTelegramMiniApp) document.documentElement.classList.add('telegram-mini-app');
// Stored sessions are initialized by the Telegram/web bootstrap below.