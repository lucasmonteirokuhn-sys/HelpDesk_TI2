"""HelpDesk TI - projeto academico. Python 3.10+ e SQLite, sem dependencias externas."""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import os
from pathlib import Path
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / 'helpdesk.db'
CSS = (BASE / 'static' / 'style.css').read_text(encoding='utf-8')
STATUS = ('Aberto', 'Em atendimento', 'Resolvido')
PRIORIDADES = ('Baixa', 'Média', 'Alta')


def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con


def password_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 260000)
    return base64.b64encode(salt + digest).decode()


def password_valid(password, stored):
    try:
        raw = base64.b64decode(stored)
        return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256', password.encode(), raw[:16], 260000), raw[16:])
    except (ValueError, TypeError):
        return False


def init_database():
    con = db()
    con.executescript((BASE / 'schema.sql').read_text(encoding='utf-8'))
    con.execute('DELETE FROM sessoes WHERE validade < ?', (datetime.now(timezone.utc).isoformat(),))
    if not con.execute('SELECT 1 FROM usuario LIMIT 1').fetchone():
        for name, email, profile, pwd in [
            ('Ana Usuária', 'usuario@helpdesk.local', 'Usuário', 'Usuario@123'),
            ('Carlos Técnico', 'tecnico@helpdesk.local', 'Técnico', 'Tecnico@123'),
        ]:
            con.execute('INSERT INTO usuario (nome,email,perfil,senha_hash) VALUES (?,?,?,?)',
                        (name,email,profile,password_hash(pwd)))
        con.executemany('INSERT INTO categoria (nome) VALUES (?)',
                        [('Hardware',), ('Software',), ('Rede e Internet',), ('Acessos e Senhas',), ('Outros',)])
        uid = con.execute("SELECT id_usuario FROM usuario WHERE perfil='Usuário'").fetchone()[0]
        cid = con.execute("SELECT id_categoria FROM categoria WHERE nome='Hardware'").fetchone()[0]
        con.execute('''INSERT INTO chamado (titulo,descricao,prioridade,status,data_abertura,id_solicitante,id_categoria)
                       VALUES (?,?,?,?,?,?,?)''',
                    ('Impressora sem toner', 'A impressora do setor ficou sem toner. Preciso de reposição.',
                     'Média','Aberto',datetime.now().strftime('%Y-%m-%d %H:%M:%S'),uid,cid))
    con.commit()
    con.close()


def esc(value):
    return html.escape(str(value if value is not None else ''), quote=True)


def stamp(value):
    if not value: return '—'
    try: return datetime.fromisoformat(value).strftime('%d/%m/%Y %H:%M')
    except ValueError: return esc(value)


def badge_status(value):
    css = {'Aberto':'open','Em atendimento':'working','Resolvido':'done'}.get(value,'')
    return f'<span class="status {css}">{esc(value)}</span>'


def page(title, content, user=None, flash=None):
    if user:
        nav = (f'<a href="/painel">Painel</a><a href="/chamados">{"Todos os chamados" if user["perfil"] == "Técnico" else "Meus chamados"}</a>'
               f'<a href="/novo">+ Novo chamado</a><form action="/sair" method="post" class="nav-form">'
               f'<input type="hidden" name="csrf" value="{esc(user["csrf"])}"><button class="nav-logout">Sair</button></form>')
        identity = f'<div class="identity">{esc(user["nome"])} <span>· {esc(user["perfil"])}</span></div>'
    else:
        nav = '<a href="/login">Entrar</a>'
        identity = ''
    flash_html = f'<div class="notice">{esc(flash)}</div>' if flash else ''
    return f'''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | HelpDesk TI</title><link rel="stylesheet" href="/static/style.css"></head>
<body><header class="topbar"><div class="bar-inner"><a href="/painel" class="brand"><span class="brand-mark">HD</span> HelpDesk <b>TI</b></a>
<nav>{nav}</nav>{identity}</div></header><main class="container">{flash_html}{content}</main>
<footer>HelpDesk TI · Projeto acadêmico · Sistema de chamados de suporte técnico</footer></body></html>'''


def csrf_input(user):
    return f'<input type="hidden" name="csrf" value="{esc(user["csrf"])}">'


def select(name, values, current=None):
    return '<select name="'+esc(name)+'" required>'+''.join(
        f'<option value="{esc(v)}" {"selected" if v == current else ""}>{esc(v)}</option>' for v in values)+'</select>'


class App(BaseHTTPRequestHandler):
    server_version = 'HelpDeskTI/1.0'

    def log_message(self, fmt, *args):
        print('%s - %s' % (self.address_string(), fmt % args))

    def send(self, data, status=200, ctype='text/html; charset=utf-8', cookie=None):
        body = data.encode('utf-8') if isinstance(data, str) else data
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; form-action 'self'; base-uri 'none'")
        if cookie: self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, path, cookie=None):
        self.send_response(303)
        self.send_header('Location', path)
        if cookie: self.send_header('Set-Cookie', cookie)
        self.send_header('Content-Length', '0')
        self.end_headers()

    def current_user(self):
        raw = self.headers.get('Cookie','')
        try:
            c = SimpleCookie(); c.load(raw); token = c['helpdesk_session'].value
        except (KeyError, ValueError): return None
        with db() as con:
            row = con.execute('''SELECT u.id_usuario,u.nome,u.email,u.perfil,s.csrf
                FROM sessoes s JOIN usuario u ON u.id_usuario=s.id_usuario
                WHERE s.token=? AND s.validade > ?''', (token,datetime.now(timezone.utc).isoformat())).fetchone()
        return dict(row) if row else None

    def need_user(self):
        user = self.current_user()
        if not user: self.redirect('/login')
        return user

    def form(self):
        length = int(self.headers.get('Content-Length','0'))
        if length > 25000: raise ValueError('Formulário muito grande.')
        content_type = self.headers.get('Content-Type', '')
        if not content_type.startswith('application/x-www-form-urlencoded'):
            raise ValueError('Formato inválido.')
        return {k:v[0] for k,v in parse_qs(self.rfile.read(length).decode('utf-8'),keep_blank_values=True).items()}

    def forbidden(self, msg='Acesso não autorizado.'):
        self.send(page('Acesso negado',f'<div class="panel"><h2>{esc(msg)}</h2><a href="/painel">Voltar</a></div>',self.current_user()),403)

    def do_GET(self):
        route = urlparse(self.path).path
        if route == '/static/style.css':
            return self.send(CSS,ctype='text/css; charset=utf-8')
        if route == '/': return self.redirect('/painel')
        if route == '/login': return self.show_login()
        user = self.need_user()
        if not user: return
        if route == '/painel': return self.dashboard(user)
        if route == '/chamados': return self.list_tickets(user)
        if route == '/novo': return self.new_ticket(user)
        if route.startswith('/chamado/') and route.split('/')[-1].isdigit():
            return self.ticket(user,int(route.split('/')[-1]))
        self.send(page('Não encontrado','<div class="panel"><h2>Página não encontrada</h2></div>',user),404)

    def do_POST(self):
        route = urlparse(self.path).path
        try: form = self.form()
        except (ValueError,UnicodeError) as error:
            return self.send(page('Erro',f'<div class="panel"><p>{esc(error)}</p></div>',self.current_user()),400)
        if route == '/login': return self.login(form)
        user = self.need_user()
        if not user: return
        if not hmac.compare_digest(form.get('csrf',''),user['csrf']): return self.forbidden('Formulário inválido. Atualize a página e tente novamente.')
        if route == '/sair':
            raw = self.headers.get('Cookie','')
            try: c=SimpleCookie(); c.load(raw); token=c['helpdesk_session'].value
            except (KeyError,ValueError): token=''
            with db() as con: con.execute('DELETE FROM sessoes WHERE token=?',(token,))
            return self.redirect('/login',cookie='helpdesk_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0')
        if route == '/novo': return self.create_ticket(user,form)
        if route.startswith('/chamado/') and route.split('/')[-1].isdigit():
            return self.update_ticket(user,int(route.split('/')[-1]),form)
        self.send(page('Não encontrado','<div class="panel"><h2>Página não encontrada</h2></div>',user),404)

    def show_login(self, error=None):
        notice = f'<div class="error">{esc(error)}</div>' if error else ''
        content = f'''<div class="login-layout"><section class="login-intro"><span class="eyebrow">SUPORTE TÉCNICO SIMPLIFICADO</span>
<h1>Seu suporte, <em>organizado.</em></h1><p>Abra solicitações, acompanhe atendimentos e mantenha todo o histórico em um só lugar.</p>
<div class="intro-pills"><span>✓ Abertura rápida</span><span>✓ Acompanhamento</span><span>✓ Histórico completo</span></div></section>
<section class="panel login-card"><h2>Entrar na plataforma</h2><p class="muted">Informe seu e-mail e senha para continuar.</p>{notice}
<form method="post" action="/login"><label>E-mail<input type="email" name="email" placeholder="seuemail@exemplo.com" required maxlength="150" autofocus></label>
<label>Senha<input type="password" name="senha" placeholder="Sua senha" required></label><button class="btn full">Acessar sistema</button></form>
<div class="demo"><strong>Acessos para demonstração</strong><p>Usuário: <code>usuario@helpdesk.local</code> / <code>Usuario@123</code></p>
<p>Técnico: <code>tecnico@helpdesk.local</code> / <code>Tecnico@123</code></p></div></section></div>'''
        self.send(page('Login',content))

    def login(self, form):
        email = form.get('email','').strip().lower()
        senha = form.get('senha','')
        with db() as con:
            user=con.execute('SELECT * FROM usuario WHERE email=?',(email,)).fetchone()
            if not user or not password_valid(senha,user['senha_hash']):
                return self.show_login('E-mail ou senha incorretos.')
            token=secrets.token_urlsafe(40)
            csrf=secrets.token_urlsafe(24)
            validade=(datetime.now(timezone.utc)+timedelta(hours=8)).isoformat()
            con.execute('INSERT INTO sessoes(token,id_usuario,csrf,validade) VALUES (?,?,?,?)',
                        (token,user['id_usuario'],csrf,validade))
        self.redirect('/painel',cookie=f'helpdesk_session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=28800')

    def accessible(self, user):
        return '' if user['perfil']=='Técnico' else 'WHERE ch.id_solicitante = ?'

    def params(self, user):
        return () if user['perfil']=='Técnico' else (user['id_usuario'],)

    def dashboard(self,user):
        with db() as con:
            rows=con.execute(f'''SELECT ch.status, COUNT(*) total FROM chamado ch {self.accessible(user)} GROUP BY ch.status''',self.params(user)).fetchall()
            recent=con.execute(f'''SELECT ch.id_chamado,ch.titulo,ch.status,ch.prioridade,ch.data_abertura,
            u.nome solicitante FROM chamado ch JOIN usuario u ON u.id_usuario=ch.id_solicitante
            {self.accessible(user)} ORDER BY ch.id_chamado DESC LIMIT 6''',self.params(user)).fetchall()
        counts={r['status']:r['total'] for r in rows}
        cards=''.join(f'<div class="metric"><span>{esc(s)}</span><strong>{counts.get(s,0)}</strong></div>' for s in STATUS)
        content=f'''<div class="heading"><div><span class="eyebrow">VISÃO GERAL</span><h1>Olá, {esc(user['nome'].split()[0])}! 👋</h1>
<p class="muted">Acompanhe suas solicitações e o andamento dos atendimentos.</p></div><a href="/novo" class="btn">+ Novo chamado</a></div>
<div class="metrics">{cards}</div><section class="panel"><div class="section-head"><h2>Últimos chamados</h2><a href="/chamados">Ver todos →</a></div>
{self.ticket_table(recent)}</section>'''
        self.send(page('Painel',content,user))

    def ticket_table(self,rows):
        if not rows: return '<p class="empty">Nenhum chamado encontrado.</p>'
        data=''.join(f'''<tr><td><a class="ticket-link" href="/chamado/{r['id_chamado']}">#{r['id_chamado']} — {esc(r['titulo'])}</a></td>
<td>{esc(r['solicitante'])}</td><td>{esc(r['prioridade'])}</td><td>{badge_status(r['status'])}</td>
<td>{stamp(r['data_abertura'])}</td></tr>''' for r in rows)
        return f'<div class="table-scroll"><table><thead><tr><th>Chamado</th><th>Solicitante</th><th>Prioridade</th><th>Status</th><th>Abertura</th></tr></thead><tbody>{data}</tbody></table></div>'

    def list_tickets(self,user):
        query=parse_qs(urlparse(self.path).query)
        filter_status=query.get('status',[''])[0]
        clauses=[]; params=[]
        if user['perfil']!='Técnico': clauses.append('ch.id_solicitante=?');params.append(user['id_usuario'])
        if filter_status in STATUS: clauses.append('ch.status=?');params.append(filter_status)
        where='WHERE '+' AND '.join(clauses) if clauses else ''
        with db() as con:
            rows=con.execute(f'''SELECT ch.*,u.nome solicitante FROM chamado ch JOIN usuario u ON ch.id_solicitante=u.id_usuario
            {where} ORDER BY ch.id_chamado DESC''',params).fetchall()
        options='<option value="">Todos os status</option>'+''.join(f'<option value="{esc(s)}" {"selected" if s==filter_status else ""}>{esc(s)}</option>' for s in STATUS)
        content=f'''<div class="heading"><div><span class="eyebrow">ATENDIMENTOS</span><h1>{'Todos os chamados' if user['perfil']=='Técnico' else 'Meus chamados'}</h1>
<p class="muted">Consulte o andamento das solicitações.</p></div><a class="btn" href="/novo">+ Novo chamado</a></div>
<section class="panel"><form class="filter" method="get" action="/chamados"><label>Filtrar por status <select name="status">{options}</select></label>
<button class="btn secondary">Filtrar</button></form>{self.ticket_table(rows)}</section>'''
        self.send(page('Chamados',content,user))

    def new_ticket(self,user,error=None,form=None):
        form=form or {}
        with db() as con: cats=con.execute('SELECT * FROM categoria ORDER BY nome').fetchall()
        options='<option value="">Selecione a categoria</option>'+''.join(f'<option value="{c["id_categoria"]}" {"selected" if str(c["id_categoria"])==form.get("categoria") else ""}>{esc(c["nome"])}</option>' for c in cats)
        priority='<option value="">Selecione a prioridade</option>'+''.join(f'<option value="{esc(p)}" {"selected" if p==form.get("prioridade") else ""}>{esc(p)}</option>' for p in PRIORIDADES)
        notice=f'<div class="error">{esc(error)}</div>' if error else ''
        content=f'''<div class="heading"><div><span class="eyebrow">ABERTURA DE SOLICITAÇÃO</span><h1>Novo chamado</h1>
<p class="muted">Descreva seu problema para que a equipe possa ajudar.</p></div></div>
<section class="panel form-panel">{notice}<form method="post" action="/novo">{csrf_input(user)}
<label>Título <input name="titulo" required maxlength="120" value="{esc(form.get('titulo',''))}" placeholder="Ex.: Computador não liga"></label>
<div class="field-grid"><label>Categoria<select name="categoria" required>{options}</select></label><label>Prioridade<select name="prioridade" required>{priority}</select></label></div>
<label>Descrição do problema<textarea name="descricao" rows="6" required maxlength="4000" placeholder="Conte o que aconteceu, quando começou e o que já tentou resolver...">{esc(form.get('descricao',''))}</textarea></label>
<div class="form-actions"><a class="btn secondary" href="/painel">Cancelar</a><button class="btn">Enviar chamado</button></div></form></section>'''
        self.send(page('Novo chamado',content,user))

    def create_ticket(self,user,form):
        titulo=form.get('titulo','').strip(); descricao=form.get('descricao','').strip()
        prioridade=form.get('prioridade','');categoria=form.get('categoria','')
        if not (3<=len(titulo)<=120 and 5<=len(descricao)<=4000 and prioridade in PRIORIDADES and categoria.isdigit()):
            return self.new_ticket(user,'Confira o título, a categoria, a prioridade e a descrição.',form)
        with db() as con:
            if not con.execute('SELECT 1 FROM categoria WHERE id_categoria=?',(int(categoria),)).fetchone():
                return self.new_ticket(user,'Categoria inválida.',form)
            cursor=con.execute('''INSERT INTO chamado(titulo,descricao,prioridade,status,data_abertura,id_solicitante,id_categoria)
              VALUES (?,?,?,?,?,?,?)''',(titulo,descricao,prioridade,'Aberto',datetime.now().strftime('%Y-%m-%d %H:%M:%S'),user['id_usuario'],int(categoria)))
            ticket_id=cursor.lastrowid
        self.redirect(f'/chamado/{ticket_id}?criado=1')

    def get_ticket(self,user,ticket_id):
        with db() as con:
            row=con.execute('''SELECT ch.*,u.nome solicitante,t.nome tecnico,c.nome categoria
             FROM chamado ch JOIN usuario u ON ch.id_solicitante=u.id_usuario
             LEFT JOIN usuario t ON ch.id_tecnico=t.id_usuario JOIN categoria c ON ch.id_categoria=c.id_categoria
             WHERE ch.id_chamado=?''',(ticket_id,)).fetchone()
        if row and (user['perfil']=='Técnico' or row['id_solicitante']==user['id_usuario']): return row
        return None

    def ticket(self,user,ticket_id,error=None):
        record=self.get_ticket(user,ticket_id)
        if not record: return self.forbidden('Chamado inexistente ou sem permissão para visualização.')
        with db() as con:
            comments=con.execute('''SELECT co.*,u.nome,u.perfil FROM comentario co JOIN usuario u ON co.id_usuario=u.id_usuario
                WHERE co.id_chamado=? ORDER BY co.id_comentario ASC''',(ticket_id,)).fetchall()
        thread=''.join(f'''<div class="comment"><div class="comment-meta"><strong>{esc(c['nome'])}</strong><span>{esc(c['perfil'])} · {stamp(c['data'])}</span></div>
<p>{esc(c['texto']).replace(chr(10),'<br>')}</p></div>''' for c in comments)
        if not thread: thread='<p class="empty">Ainda não há comentários. Inicie a conversa abaixo.</p>'
        notice='<div class="notice">Chamado criado com sucesso!</div>' if 'criado=1' in self.path else ''
        if error: notice=f'<div class="error">{esc(error)}</div>'
        technician_controls=''
        if user['perfil']=='Técnico':
            technician_controls=f'''<div class="technician-controls"><h3>Gerenciar atendimento</h3><label>Status
            {select('status',STATUS,record['status'])}</label><p class="muted small">Ao salvar, você será associado como técnico responsável.</p></div>'''
        content=f'''<div class="heading"><div><span class="eyebrow">DETALHES DO ATENDIMENTO</span><h1>Chamado #{ticket_id}</h1>
<p class="muted">Aberto em {stamp(record['data_abertura'])}</p></div><a class="btn secondary" href="/chamados">← Voltar aos chamados</a></div>{notice}
<div class="ticket-layout"><section class="panel"><div class="ticket-header"><h2>{esc(record['titulo'])}</h2>{badge_status(record['status'])}</div>
<div class="ticket-meta"><div><span>Solicitante</span><strong>{esc(record['solicitante'])}</strong></div>
<div><span>Técnico</span><strong>{esc(record['tecnico'] or 'Não atribuído')}</strong></div>
<div><span>Categoria</span><strong>{esc(record['categoria'])}</strong></div><div><span>Prioridade</span><strong>{esc(record['prioridade'])}</strong></div></div>
<h3>Descrição do problema</h3><p class="description">{esc(record['descricao']).replace(chr(10),'<br>')}</p></section>
<section class="panel"><h2>Histórico de comentários</h2><div class="thread">{thread}</div>
<form method="post" action="/chamado/{ticket_id}">{csrf_input(user)}<label>Escreva um comentário
<textarea name="comentario" rows="4" maxlength="2000" placeholder="Digite sua mensagem..."></textarea></label>
{technician_controls}<button class="btn full">{'Salvar atendimento' if user['perfil']=='Técnico' else 'Enviar comentário'}</button></form></section></div>'''
        self.send(page(f'Chamado #{ticket_id}',content,user))

    def update_ticket(self,user,ticket_id,form):
        record=self.get_ticket(user,ticket_id)
        if not record: return self.forbidden('Chamado inexistente ou sem permissão para alteração.')
        comentario=form.get('comentario','').strip()
        if len(comentario)>2000: return self.ticket(user,ticket_id,'Comentário muito longo.')
        is_tech=user['perfil']=='Técnico'
        new_status=form.get('status',record['status']) if is_tech else record['status']
        if new_status not in STATUS: return self.ticket(user,ticket_id,'Status inválido.')
        if not comentario and (not is_tech or new_status==record['status']):
            return self.ticket(user,ticket_id,'Escreva um comentário ou altere o status.')
        with db() as con:
            if comentario:
                con.execute('INSERT INTO comentario(texto,data,id_chamado,id_usuario) VALUES (?,?,?,?)',
                  (comentario,datetime.now().strftime('%Y-%m-%d %H:%M:%S'),ticket_id,user['id_usuario']))
            if is_tech:
                con.execute('UPDATE chamado SET status=?, id_tecnico=? WHERE id_chamado=?',
                            (new_status,user['id_usuario'],ticket_id))
        self.redirect(f'/chamado/{ticket_id}')


if __name__ == '__main__':
    init_database()
    host = os.environ.get('HELPDESK_HOST','127.0.0.1')
    port = int(os.environ.get('HELPDESK_PORT','8000'))
    print(f'HelpDesk TI iniciado em http://{host}:{port}')
    print('Para encerrar: Ctrl+C')
    ThreadingHTTPServer((host,port),App).serve_forever()
