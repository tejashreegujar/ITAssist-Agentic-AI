"""Streamlit composition root. Run only on loopback."""
import streamlit as st
from app.ui.api_client import Client, ApiError, Session

st.set_page_config(page_title='ITAssist | Operations',page_icon='🛡️',layout='wide')
api=Client()
ss=st.session_state
for key,value in {'session':None,'history':[],'turn':None,'approval_ids':[],'uncertain':False}.items():
    if key not in ss: ss[key]=value

def remember(turn):
    ss.turn=turn
    if turn.approval_id and turn.approval_id not in ss.approval_ids:
        ss.approval_ids.append(turn.approval_id)

def attach(session,turn=None):
    ss.session=session
    ss.history=[]
    ss.approval_ids=[]
    ss.uncertain=False
    ss.turn=None
    if turn: remember(turn)

def submit(text):
    if ss.uncertain:
        st.warning('Refresh session state before submitting again.')
        return
    try:
        with st.spinner('Processing request…'):
            turn=api.message(ss.session,text)
        remember(turn)
        ss.history.extend([('user',text),('assistant',turn.response or 'No response returned.')])
    except ApiError as exc:
        ss.uncertain=True
        st.error(str(exc))

def show_turn():
    if ss.turn:
        st.text(ss.turn.response or 'No response yet.')
        st.caption(f'Status: {ss.turn.request_status} | Intent: {ss.turn.intent} | Request: {ss.turn.request_id}')
        if ss.turn.error_code: st.error(ss.turn.error_code)

st.sidebar.title('ITAssist AI')
st.sidebar.caption('ENTERPRISE SUPPORT · RELEASE 3B')
page=st.sidebar.radio('Workspace',['Overview','AI Assistant','Support Tickets','Human Approvals','Knowledge Base','Audit History','Diagnostics','Settings','AI Operations Center'])
try:
    ready=api.health().get('status')=='ready'
except ApiError:
    ready=False
st.sidebar.write('🟢 API ready' if ready else '🔴 API unavailable')
with st.sidebar.form('login',clear_on_submit=True):
    employee=st.text_input('Employee ID')
    password=st.text_input('Password',type='password')
    login=st.form_submit_button('Sign in / new session',disabled=not ready)
if login:
    employee_id = employee.strip().upper()

    if not employee_id:
        st.sidebar.warning("Please enter your Employee ID.")

    elif not password:
        st.sidebar.warning("Please enter your password.")

    elif len(employee_id) > 32 or len(password) > 128:
        st.sidebar.warning("Invalid credential length.")

    else:
        try:
            attach(api.login(employee_id, password))

        except ApiError as exc:
            st.sidebar.error(str(exc))
with st.sidebar.expander('Resume existing session'):
    with st.form('resume',clear_on_submit=True):
        sid=st.text_input('Session ID')
        token=st.text_input('Session token',type='password')
        resume=st.form_submit_button('Resume',disabled=not ready)
    if resume:
        try:
            candidate=Session(session_id=sid.strip(),session_token=token.strip())
            attach(candidate,api.state(candidate))
        except ApiError as exc: st.error(str(exc))
if ss.session:
    st.sidebar.caption(ss.session.session_id)
    if st.sidebar.button('Refresh session state',disabled=not ready):
        try:
            remember(api.state(ss.session))
            # A state read cannot prove a timed-out mutation did not execute.
            if ss.uncertain: st.warning("Outcome still uncertain; inspect records before starting a new session.")
        except ApiError as exc: st.error(str(exc))
    if st.sidebar.button('Sign out (revoke token)',disabled=not ready):
        try:
            api.logout(ss.session)
            attach(None)
            st.rerun()
        except ApiError as exc: st.sidebar.error(str(exc))
    if st.sidebar.button('Disconnect'):
        attach(None)
        st.rerun()
st.title(page)
if not ready:
    st.warning('Start the local FastAPI server, then refresh this page.')
    if st.button('Retry connection'): st.rerun()
    st.stop()
if not ss.session:
    st.info('Create or resume a session using the sidebar.')
    st.stop()
if ss.uncertain: st.warning('Previous submission outcome is uncertain. Refresh session state before another mutation; do not blindly retry.')
try:
    identity = api.call(
        'GET',
        api.path(ss.session) + '/identity',
        ss.session
    )

    st.sidebar.caption(
        f"{identity.get('employee_id')} · {identity.get('role')}"
    )

    if page == 'Overview':
        pending=api.pending(ss.session)
        a,b,c=st.columns(3)
        a.metric('API readiness','Ready')
        b.metric('Pending approvals',len(pending))
        c.metric('Browser chat turns',len(ss.history)//2)
        st.caption('Session-scoped live values; not organization-wide metrics.')
        st.subheader('Latest request'); show_turn()
        st.subheader('Validated Release 2B baseline')
        st.write('643 automated tests passed in 24.68 seconds (12 Dec 2026). Historical validation, not a live test run.')
    elif page=='AI Assistant':
        for role,text in ss.history:
            with st.chat_message(role): st.text(text)
        if not ss.history: show_turn()
        text=st.chat_input('Describe your IT issue',max_chars=4000,disabled=ss.uncertain)
        if text and text.strip():
            submit(text.strip())
            if not ss.uncertain: st.rerun()
        if st.button('Cancel pending request',disabled=ss.uncertain):
            submit('/cancel')
            if not ss.uncertain: st.rerun()
    elif page=='Support Tickets':
        with st.form('lookup'):
            ticket=st.text_input('Ticket ID')
            lookup=st.form_submit_button('Look up ticket',disabled=ss.uncertain)
        if lookup:
            import re
            if re.fullmatch(r'TKT[A-Z0-9]+',ticket.strip().upper()): submit('Check ticket '+ticket.strip().upper())
            else: st.error('Enter a valid ticket ID.')
        with st.form('create_ticket'):
            employee=st.text_input('Employee ID')
            issue=st.text_area('Issue description',max_chars=3500)
            create=st.form_submit_button('Request ticket creation',disabled=ss.uncertain)
        if create:
            import re
            if re.fullmatch(r'EMP[0-9]+',employee.strip().upper()) and issue.strip(): submit(f'Create a ticket for {employee.strip().upper()}. {issue.strip()}')
            else: st.error('Enter a valid employee ID and issue.')
        show_turn()
    elif page=='Human Approvals':
        pending=api.pending(ss.session)
        if not pending: st.info('No pending approvals.')
        for item in pending:
            if item.approval_id not in ss.approval_ids: ss.approval_ids.append(item.approval_id)
            with st.container(border=True):
                st.text(item.approval_id); st.write('Existing ticket:',item.existing_ticket_id); st.write('Expires:',item.expires_at)
                with st.form(item.approval_id):
                    action=st.radio('Decision',['reject','approve'],horizontal=True)
                    confirmed=st.checkbox('I reviewed the potential duplicate and confirm this decision.')
                    send=st.form_submit_button('Submit decision',disabled=ss.uncertain or identity.get("role") not in ("support","admin"))
                if send and confirmed:
                    try:
                        remember(api.decide(ss.session,item.approval_id,action)); st.rerun()
                    except ApiError as exc: ss.uncertain=True; st.error(str(exc))
                elif send: st.warning('Confirmation required.')
        show_turn()
    elif page=='Knowledge Base':
        articles=api.details(ss.session,'knowledge')
        search=st.text_input('Filter published articles').casefold()
        for article in articles:
            if search in (article['title']+' '+article['category']+' '+article['article_id']).casefold():
                with st.expander(article['article_id']+' — '+article['title']):
                    st.text(article['content']); st.caption(f"Version {article['version']} · {article['category']}")
        with st.form('retrieval'):
            query=st.text_input('Test an IT knowledge question',max_chars=4000)
            go=st.form_submit_button('Send to assistant',disabled=ss.uncertain)
        if go and query.strip(): submit(query.strip())
        st.caption('Uses normal agent routing; not a read-only retrieval sandbox. Use knowledge questions only.')
        show_turn()
    elif page=='Audit History':
        aid=st.text_input('Approval ID',value=ss.approval_ids[-1] if ss.approval_ids else '')
        if st.button('Load audit') and aid.strip(): st.dataframe(api.audit(ss.session,aid.strip()),hide_index=True)
    elif page=='Diagnostics':
        d=api.details(ss.session,'diagnostics')
        st.subheader('Latest request routing'); st.json({k:v for k,v in d.items() if k not in ('articles','execution_history','retrieval')})
        if d.get('retrieval'): st.subheader('Retrieval'); st.json(d['retrieval']); st.dataframe(d.get('articles',[]),hide_index=True)
        st.subheader('Execution trace'); st.dataframe(d.get('execution_history',[]),hide_index=True)
    elif page=='AI Operations Center':
        if identity.get('role') != 'admin':
            st.warning('Administrator access required.')
        else:
            hours=st.selectbox('Time window (hours)',[1,24,168,720],index=1)
            d=api.call('GET',api.path(ss.session)+f'/analytics?hours={hours}',ss.session)
            if d['truncated']: st.warning('Showing newest 10,000 events only.')
            a,b,c=st.columns(3)
            a.metric('Conversation turns',d['turns']['count'])
            b.metric('Failed turns',d['turns']['failed'])
            c.metric('P95 latency (ms)',d['turns']['p95_ms'])
            st.caption('Costs are estimates; missing values mean unavailable. Partial totals cover known calls only. Node latency is not independent agent timing.')
            for label,key in [('Provider usage','providers'),('Agent routing','agents'),('Node latency','nodes'),('RAG retrieval','rag')]:
                st.subheader(label); st.dataframe(d[key],hide_index=True)
            security=d.get('security', {})
            if security:
                st.subheader('AI Security Operations')
                a,b,c=st.columns(3)
                a.metric('Security blocks',security['blocks'])
                b.metric('Other failed turns',security['other_failed_turns'])
                c.metric('Pre-LLM blocks',security['pre_llm_blocks'])
                st.caption('Observed events only. Other failures exclude traces with a recorded security block; incomplete telemetry can affect counts.')
                st.dataframe(security['by_stage'],hide_index=True)
                if security['traces']:
                    selected=st.selectbox('Security trace',security['traces'])
                    st.dataframe(api.call('GET',api.path(ss.session)+'/analytics/'+selected,ss.session)['events'],hide_index=True)
            if d['traces']:
                trace=st.selectbox('Recent conversation trace',d['traces'])
                st.dataframe(api.call('GET',api.path(ss.session)+'/analytics/'+trace,ss.session)['events'],hide_index=True)
    elif page=='Settings':
        st.json(api.details(ss.session,'settings'))
        st.caption('Read-only backend settings. Restart API after changing environment configuration.')
        st.warning('Authenticated local session. Ticket access is restricted to your employee identity.')
        with st.expander('Session recovery credentials'):
            if st.checkbox('Reveal token for private local recovery'):
                st.code(ss.session.session_token.get_secret_value())
                st.caption('Treat this token as a password. Do not share it.')
except ApiError as exc:
    st.error(str(exc))
