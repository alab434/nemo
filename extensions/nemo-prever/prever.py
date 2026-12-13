## Plugin de pré-visualização para o Nemo

import csv
import io
import os
import tarfile
import zipfile
from datetime import datetime

import gi
try:
    gi.require_version('GtkSource', '4')
except ValueError:
    gi.require_version('GtkSource', '3.0')

from gi.repository import Nemo, GObject, Gtk, Gio, Gdk, GtkSource, Pango


class PluginPreverNemo(GObject.GObject, Nemo.MenuProvider):

    def __init__(self):
        super().__init__()
        self.janela_painel = None
        self.modo_tabela = False
        self.modo_csv = False
        self.termo_busca = ''
        self.tipos_texto = ['text/', 'application/json', 'application/xml', 'application/javascript']
        ## Extensões liberadas para visualização, independentemente do MIME
        self.extensoes_texto = {
            '.sh', '.desktop', '.lsp', '.dcl', '.mnu',
            '.obj', '.mtl', 
            '.toml', '.conf', '.cfg', '.ini', '.yml',
            '.srt', '.md',
            '.log'
        }
        self.tipos_compactados = [
            'application/zip', 'application/x-tar', 'application/gzip',
            'application/x-bzip2', 'application/x-xz',
            'application/x-compressed-tar', 'application/x-tar+gzip',
            'application/x-bzip-compressed-tar', 'application/x-xz-compressed-tar',
        ]

    ## API do Nemo
    def get_file_items(self, janela, arquivos):
        self.janela_nemo = janela   ## referência para alinhar o painel
        if len(arquivos) != 1:
            return []

        arquivo = arquivos[0]
        arquivo_gio = Gio.File.new_for_uri(arquivo.get_uri())
        informacao = arquivo_gio.query_info('standard::content-type', Gio.FileQueryInfoFlags.NONE, None)
        tipo_mime = informacao.get_content_type()

        ## A extensão tem prioridade: cobre tipos cujo MIME não é "text/*"
        extensao = os.path.splitext(arquivo.get_name().lower())[1]
        eh_texto = (extensao in self.extensoes_texto
                    or any(tipo_mime.startswith(t) for t in self.tipos_texto))
        eh_compactado = tipo_mime in self.tipos_compactados
        if not (eh_texto or eh_compactado):
            return []

        if eh_compactado:
            rotulo = 'Ver conteúdo compactado'
        elif extensao == '.csv' or tipo_mime == 'text/csv':
            rotulo = 'Ver conteúdo da tabela'
        else:
            rotulo = 'Ver conteúdo do arquivo'

        item_menu = Nemo.MenuItem(
            name='PluginPrever::Mostrar',
            label=rotulo,
            tip='Abre uma janela com o conteúdo do arquivo.',
            icon='gtk-file'
        )
        item_menu.connect('activate', self.ao_ativar_menu, arquivo, tipo_mime, eh_compactado)
        return [item_menu]

    def ao_ativar_menu(self, menu, arquivo, tipo_mime, eh_compactado):
        arquivo_gio = Gio.File.new_for_uri(arquivo.get_uri())
        nome = arquivo.get_name()
        try:
            sucesso, conteudo, etag = arquivo_gio.load_contents(None)
            if eh_compactado:
                self.conteudo_compactado = conteudo
                self.tipo_mime_compactado = tipo_mime
                self.pasta_origem = arquivo_gio.get_parent()
                itens = self.listar_compactado(conteudo, tipo_mime)
                self.mostrar_painel(nome, itens=itens)
            else:
                texto = conteudo.decode('utf-8', errors='ignore')
                extensao = os.path.splitext(nome.lower())[1]
                if extensao == '.csv' or tipo_mime == 'text/csv':
                    dados_csv = self.ler_csv(texto)
                    self.mostrar_painel(nome, dados_csv=dados_csv,
                                        tipo_mime=tipo_mime, tamanho_bytes=len(conteudo))
                else:
                    self.mostrar_painel(nome, texto=texto,
                                        tipo_mime=tipo_mime, tamanho_bytes=len(conteudo))
        except Exception as erro:
            self.mostrar_painel(nome, texto=f'Erro ao ler o arquivo:\n{erro}',
                                tipo_mime='text/plain', tamanho_bytes=0)

    ## Lê o compactado em memória e devolve tuplas (nome, tamanho, data)
    def listar_compactado(self, conteudo, tipo_mime):
        fluxo = io.BytesIO(conteudo)
        itens = []
        if tipo_mime == 'application/zip':
            with zipfile.ZipFile(fluxo) as pacote_zip:
                for entrada in pacote_zip.infolist():
                    data = datetime(*entrada.date_time).strftime('%Y-%m-%d %H:%M')
                    itens.append((entrada.filename, entrada.file_size, data))
        else:
            modo = 'r'
            if 'gzip' in tipo_mime:
                modo = 'r:gz'
            elif 'bzip' in tipo_mime:
                modo = 'r:bz2'
            elif 'xz' in tipo_mime:
                modo = 'r:xz'
            with tarfile.open(fileobj=fluxo, mode=modo) as pacote_tar:
                for membro in pacote_tar.getmembers():
                    data = datetime.fromtimestamp(membro.mtime).strftime('%Y-%m-%d %H:%M')
                    itens.append((membro.name, membro.size, data))
        return itens

    ## Formata bytes em unidade legível
    def formatar_tamanho(self, tamanho):
        valor = float(tamanho)
        for unidade in ['B', 'KB', 'MB', 'GB', 'TB']:
            if valor < 1024 or unidade == 'TB':
                return f'{int(valor)} B' if unidade == 'B' else f'{valor:.1f} {unidade}'
            valor /= 1024

    def mostrar_painel(self, titulo, texto=None, itens=None, tipo_mime=None, tamanho_bytes=0, dados_csv=None):
        if self.janela_painel:
            self.janela_painel.destroy()

        self.modo_csv = dados_csv is not None
        self.modo_tabela = (itens is not None) or self.modo_csv
        self.termo_busca = ''

        ## Posição: alinha à direita do Nemo; sem referência, usa o monitor do ponteiro
        largura = 800
        altura = 960
        display = Gdk.Display.get_default()
        janela_nemo = getattr(self, 'janela_nemo', None)
        if janela_nemo is not None:
            nemo_x, nemo_y = janela_nemo.get_position()
            nemo_largura, nemo_altura = janela_nemo.get_size()
            monitor = (display.get_monitor_at_point(nemo_x, nemo_y)
                       or display.get_primary_monitor() or display.get_monitor(0))
            geometria = monitor.get_geometry()
            pos_x = nemo_x + nemo_largura - largura
            pos_y = nemo_y
        else:
            ponteiro = display.get_default_seat().get_pointer()
            tela, px, py = ponteiro.get_position()
            monitor = (display.get_monitor_at_point(px, py)
                       or display.get_primary_monitor() or display.get_monitor(0))
            geometria = monitor.get_geometry()
            pos_x = geometria.x + geometria.width - largura - 12
            pos_y = geometria.y + 40
        altura = min(altura, geometria.height - 60)
        pos_x = max(geometria.x, min(pos_x, geometria.x + geometria.width - largura))
        pos_y = max(geometria.y, min(pos_y, geometria.y + geometria.height - altura))

        janela = Gtk.Window(title=f'Painel: {titulo}')
        janela.set_default_size(largura, altura)
        janela.set_size_request(420, 300)
        janela.set_resizable(True)
        janela.move(pos_x, pos_y)
        janela.connect('key-press-event', self.ao_pressionar_tecla)
        janela.connect('destroy', self.ao_destruir_janela)
        self.janela_painel = janela

        cabecalho = Gtk.HeaderBar()
        cabecalho.set_show_close_button(True)
        cabecalho.set_title(titulo)
        if self.modo_csv:
            n_cols = len(dados_csv['cabecalhos'])
            mostradas = len(dados_csv['linhas'])
            extra = f' (primeiras {mostradas})' if dados_csv['total'] > mostradas else ''
            cabecalho.set_subtitle(f"{dados_csv['total']} linhas{extra} • {n_cols} colunas • separador '{dados_csv['separador']}'")
        elif itens is not None:
            total = sum(t for _, t, _ in itens)
            cabecalho.set_subtitle(f'{len(itens)} itens • {self.formatar_tamanho(total)}')
        else:
            linhas = texto.count('\n') + 1
            cabecalho.set_subtitle(f'{linhas} linhas • {self.formatar_tamanho(tamanho_bytes)}')
            self.botao_quebra = Gtk.ToggleButton()
            self.botao_quebra.add(Gtk.Image.new_from_icon_name('format-justify-fill', Gtk.IconSize.BUTTON))
            self.botao_quebra.set_tooltip_text('Quebrar linhas (Alt+Z)')
            self.botao_quebra.set_active(True)
            self.botao_quebra.connect('toggled', self.ao_alternar_quebra)
            cabecalho.pack_end(self.botao_quebra)
        janela.set_titlebar(cabecalho)

        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        janela.add(caixa)

        ## Busca sempre visível
        caixa_busca = Gtk.Box(spacing=8)
        caixa_busca.set_margin_start(8)
        caixa_busca.set_margin_end(8)
        caixa_busca.set_margin_top(6)
        caixa_busca.set_margin_bottom(6)
        self.entrada_busca = Gtk.SearchEntry()
        self.entrada_busca.set_placeholder_text('Buscar… (Enter = próxima)')
        self.rotulo_contagem = Gtk.Label(label='')
        caixa_busca.pack_start(self.entrada_busca, True, True, 0)
        caixa_busca.pack_start(self.rotulo_contagem, False, False, 0)
        caixa.pack_start(caixa_busca, False, False, 0)
        self.entrada_busca.connect('search-changed', self.ao_alterar_busca)
        self.entrada_busca.connect('activate', self.ao_acionar_busca)

        rolagem = Gtk.ScrolledWindow()
        rolagem.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        if self.modo_csv:
            rolagem.add(self.criar_tabela_csv(dados_csv))
        elif itens is not None:
            rolagem.add(self.criar_tabela_arquivos(itens))
        else:
            rolagem.add(self.criar_visualizador_texto(texto, titulo, tipo_mime))
        caixa.pack_start(rolagem, True, True, 0)

        janela.set_position(Gtk.WindowPosition.NONE)
        janela.set_gravity(Gdk.Gravity.STATIC)

        ## Reposiciona ao mapear (o WM pode centralizar)
        def ao_mapear(widget, evento):
            widget.move(pos_x, pos_y)
            widget.disconnect(id_mapa)
            return False
        id_mapa = janela.connect('map-event', ao_mapear)

        janela.show_all()
        janela.move(pos_x, pos_y)
        if janela.get_window():
            janela.get_window().move(pos_x, pos_y)

    ## Visualizador de texto com realce de sintaxe (GtkSource)
    def criar_visualizador_texto(self, texto, nome_arquivo, tipo_mime):
        visualizador = GtkSource.View()
        visualizador.set_editable(False)
        visualizador.set_cursor_visible(False)
        visualizador.set_monospace(True)
        visualizador.set_show_line_numbers(True)
        visualizador.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)   ## quebra ligada por padrão
        visualizador.set_left_margin(12)
        visualizador.set_right_margin(12)
        visualizador.set_top_margin(10)
        visualizador.set_bottom_margin(10)
        visualizador.set_pixels_above_lines(2)
        self.visualizador = visualizador

        buffer_texto = visualizador.get_buffer()
        buffer_texto.set_text(texto)
        self.buffer_texto = buffer_texto

        ## Detecta a linguagem pelo nome/MIME e ativa o realce
        linguagem = GtkSource.LanguageManager.get_default().guess_language(nome_arquivo, tipo_mime)
        buffer_texto.set_language(linguagem)
        buffer_texto.set_highlight_syntax(True)

        ## Esquema de cores conforme o tema do sistema
        prefere_escuro = Gtk.Settings.get_default().get_property('gtk-application-prefer-dark-theme')
        esquema = GtkSource.StyleSchemeManager.get_default().get_scheme(
            'oblivion' if prefere_escuro else 'classic')
        if esquema:
            buffer_texto.set_style_scheme(esquema)

        ## Fonte maior e calha de números com fundo preto / texto branco
        provedor_css = Gtk.CssProvider()
        provedor_css.load_from_data(b'''
            textview, textview text {
                font-size: 12pt;
            }
            textview border.left, textview gutter {
                background-color: #000000;
                color: #ffffff;
            }
        ''')
        visualizador.get_style_context().add_provider(
            provedor_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        ## Marca amarela usada para destacar as ocorrências da busca
        self.marca_busca = buffer_texto.create_tag(
            'ocorrencia_busca', background='#ffe680', foreground='#000000')
        return visualizador

    ## Lê o CSV, detecta o separador pela 1ª linha (padrão ';') e limita a 1024 linhas
    def ler_csv(self, texto):
        linhas_texto = texto.splitlines()
        primeira = linhas_texto[0] if linhas_texto else ''
        candidatos = [';', ',', '\t', '|']
        separador = max(candidatos, key=lambda s: primeira.count(s))
        if primeira.count(separador) == 0:
            separador = ';'
        registros = list(csv.reader(io.StringIO(texto), delimiter=separador))
        if not registros:
            return {'cabecalhos': ['(vazio)'], 'linhas': [], 'separador': separador, 'total': 0}
        cabecalhos = registros[0]
        n = len(cabecalhos)
        linhas = [(r + [''] * n)[:n] for r in registros[1:1025]]
        return {'cabecalhos': cabecalhos, 'linhas': linhas,
                'separador': separador, 'total': len(registros) - 1}

    ## Tabela dinâmica com uma coluna por cabeçalho do CSV
    def criar_tabela_csv(self, dados):
        cabecalhos = dados['cabecalhos']
        n = len(cabecalhos)
        modelo = Gtk.ListStore(*([str] * n))
        for linha in dados['linhas']:
            modelo.append(linha)
        self.modelo_base = modelo

        self.modelo_filtro = modelo.filter_new()
        self.modelo_filtro.set_visible_func(self.filtrar_linhas)
        self.modelo_ordenado = Gtk.TreeModelSort.new_with_model(self.modelo_filtro)

        arvore = Gtk.TreeView(model=self.modelo_ordenado)
        arvore.set_headers_clickable(True)
        self.arvore = arvore

        for i, titulo in enumerate(cabecalhos):
            renderizador = Gtk.CellRendererText()
            renderizador.set_property('ellipsize', Pango.EllipsizeMode.END)
            coluna = Gtk.TreeViewColumn(titulo or f'Coluna {i + 1}', renderizador, text=i)
            coluna.set_sort_column_id(i)
            coluna.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            coluna.set_fixed_width(200)
            coluna.set_resizable(True)
            coluna.set_min_width(80)
            arvore.append_column(coluna)
        return arvore

    ## Tabela ordenável com seleção múltipla e menu de extração
    def criar_tabela_arquivos(self, itens):
        ## Tamanho como inteiro para ordenação numérica correta
        modelo = Gtk.ListStore(str, GObject.TYPE_INT64, str)
        for nome, tamanho, data in itens:
            modelo.append([nome, tamanho, data])
        self.modelo_base = modelo

        ## Filtro (busca) + ordenação (clique no cabeçalho)
        self.modelo_filtro = modelo.filter_new()
        self.modelo_filtro.set_visible_func(self.filtrar_linhas)
        self.modelo_ordenado = Gtk.TreeModelSort.new_with_model(self.modelo_filtro)

        arvore = Gtk.TreeView(model=self.modelo_ordenado)
        arvore.set_headers_clickable(True)
        arvore.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)   ## Ctrl/Shift selecionam várias
        arvore.connect('button-press-event', self.ao_clicar_tabela)
        self.arvore = arvore

        ## Coluna Nome
        renderizador_nome = Gtk.CellRendererText()
        coluna_nome = Gtk.TreeViewColumn('Nome', renderizador_nome, text=0)
        coluna_nome.set_sort_column_id(0)
        coluna_nome.set_resizable(True)
        coluna_nome.set_expand(True)
        arvore.append_column(coluna_nome)

        ## Coluna Tamanho (alinhada à direita, formatada)
        renderizador_tamanho = Gtk.CellRendererText()
        renderizador_tamanho.set_property('xalign', 1.0)
        coluna_tamanho = Gtk.TreeViewColumn('Tamanho', renderizador_tamanho)
        coluna_tamanho.set_cell_data_func(renderizador_tamanho, self.renderizar_tamanho)
        coluna_tamanho.set_sort_column_id(1)
        arvore.append_column(coluna_tamanho)

        ## Coluna Data
        renderizador_data = Gtk.CellRendererText()
        coluna_data = Gtk.TreeViewColumn('Data', renderizador_data, text=2)
        coluna_data.set_sort_column_id(2)
        arvore.append_column(coluna_data)

        return arvore

    ## Converte as linhas selecionadas (modelo ordenado) em nomes do modelo base
    def obter_nomes_selecionados(self):
        selecao = self.arvore.get_selection()
        modelo_ordenado, caminhos = selecao.get_selected_rows()
        nomes = []
        for caminho in caminhos:
            iter_ordenado = modelo_ordenado.get_iter(caminho)
            iter_filtro = modelo_ordenado.convert_iter_to_child_iter(iter_ordenado)
            iter_base = self.modelo_filtro.convert_iter_to_child_iter(iter_filtro)
            nomes.append(self.modelo_base.get_value(iter_base, 0))
        return nomes

    ## Clique direito na tabela: menu de extração em três grupos
    def ao_clicar_tabela(self, arvore, evento):
        if evento.button != 3:
            return False

        ## Se a linha clicada não está na seleção, seleciona só ela
        info = arvore.get_path_at_pos(int(evento.x), int(evento.y))
        if info:
            caminho = info[0]
            selecao = arvore.get_selection()
            if not selecao.path_is_selected(caminho):
                selecao.unselect_all()
                selecao.select_path(caminho)

        tem_selecao = bool(self.obter_nomes_selecionados())
        menu = Gtk.Menu()

        ## Auxilia na criação de cada item: escopo, sem_pastas, escolher_destino
        def adicionar(rotulo, escopo, sem_pastas, escolher_destino, sensivel=True):
            item = Gtk.MenuItem(label=rotulo)
            item.set_sensitive(sensivel)
            item.connect('activate', self.ao_extrair, escopo, sem_pastas, escolher_destino)
            menu.append(item)

        ## Grupo 1: seleção com estrutura de pastas
        adicionar('Extrair aqui', 'selecao', False, False, tem_selecao)
        adicionar('Extrair para…', 'selecao', False, True, tem_selecao)
        menu.append(Gtk.SeparatorMenuItem())

        ## Grupo 2: somente os arquivos, sem recriar pastas
        adicionar('Extrair arquivo aqui', 'selecao', True, False, tem_selecao)
        adicionar('Extrair arquivo para…', 'selecao', True, True, tem_selecao)
        menu.append(Gtk.SeparatorMenuItem())

        ## Grupo 3: todos os arquivos com estrutura de pastas
        adicionar('Extrair tudo', 'tudo', False, False)
        adicionar('Extrair tudo para…', 'tudo', False, True)

        menu.show_all()
        menu.popup_at_pointer(evento)
        return True

    ## Dispatcher único: decide escopo, modo e destino da extração
    def ao_extrair(self, item, escopo, sem_pastas, escolher_destino):
        nomes = (self.obter_todos_nomes() if escopo == 'tudo'
                 else self.obter_nomes_selecionados())
        if not nomes:
            return
        if escolher_destino:
            destino = self.escolher_pasta_destino()
            if destino is None:
                return
        else:
            destino = self.pasta_origem
        extraidos, erros = self.extrair_selecionados(destino, nomes, sem_pastas)
        self.informar_resultado(extraidos, erros, destino.get_path())

    ## Lista todos os nomes do compactado (modelo base, sem filtro)
    def obter_todos_nomes(self):
        return [linha[0] for linha in self.modelo_base]

    ## Diálogo para escolher/criar a pasta de destino
    def escolher_pasta_destino(self):
        dialogo = Gtk.FileChooserDialog(
            title='Escolher pasta de destino',
            transient_for=self.janela_painel,
            action=Gtk.FileChooserAction.SELECT_FOLDER)
        dialogo.add_buttons('_Cancelar', Gtk.ResponseType.CANCEL,
                            '_Extrair', Gtk.ResponseType.OK)
        dialogo.set_current_folder(self.pasta_origem.get_path())
        dialogo.set_create_folders(True)
        resposta = dialogo.run()
        destino = (Gio.File.new_for_path(dialogo.get_filename())
                   if resposta == Gtk.ResponseType.OK else None)
        dialogo.destroy()
        return destino

    ## Extrai na pasta de origem do compactado
    def extrair_aqui(self, item):
        nomes = self.obter_nomes_selecionados()
        if nomes:
            extraidos, erros = self.extrair_selecionados(self.pasta_origem, nomes)
            self.informar_resultado(extraidos, erros, self.pasta_origem.get_path())

    ## Pede a pasta de destino (permite criar nova) e extrai
    def extrair_para(self, item):
        nomes = self.obter_nomes_selecionados()
        if not nomes:
            return
        dialogo = Gtk.FileChooserDialog(
            title='Escolher pasta de destino',
            transient_for=self.janela_painel,
            action=Gtk.FileChooserAction.SELECT_FOLDER)
        dialogo.add_buttons('_Cancelar', Gtk.ResponseType.CANCEL,
                            '_Extrair', Gtk.ResponseType.OK)
        dialogo.set_current_folder(self.pasta_origem.get_path())
        dialogo.set_create_folders(True)   ## botão "Criar pasta" no diálogo
        resposta = dialogo.run()
        destino = (Gio.File.new_for_path(dialogo.get_filename())
                   if resposta == Gtk.ResponseType.OK else None)
        dialogo.destroy()
        if destino:
            extraidos, erros = self.extrair_selecionados(destino, nomes)
            self.informar_resultado(extraidos, erros, destino.get_path())

    ## Extrai os nomes escolhidos; sem_pastas=True grava só o arquivo, sem recriar diretórios
    def extrair_selecionados(self, destino, nomes, sem_pastas=False):
        fluxo = io.BytesIO(self.conteudo_compactado)
        caminho_base = destino.get_path()
        extraidos = 0
        erros = []
        try:
            if self.tipo_mime_compactado == 'application/zip':
                with zipfile.ZipFile(fluxo) as pacote:
                    for nome in nomes:
                        if sem_pastas:
                            if nome.endswith('/'):
                                continue   ## pasta: nada a extrair neste modo
                            dados = pacote.read(nome)
                            alvo = self.caminho_unico(caminho_base, os.path.basename(nome))
                            with open(alvo, 'wb') as saida:
                                saida.write(dados)
                        else:
                            pacote.extract(nome, path=caminho_base)
                        extraidos += 1
            else:
                modo = 'r'
                if 'gzip' in self.tipo_mime_compactado:
                    modo = 'r:gz'
                elif 'bzip' in self.tipo_mime_compactado:
                    modo = 'r:bz2'
                elif 'xz' in self.tipo_mime_compactado:
                    modo = 'r:xz'
                with tarfile.open(fileobj=fluxo, mode=modo) as pacote:
                    for nome in nomes:
                        ## bloqueia caminhos absolutos, ".." e links
                        if nome.startswith('/') or '..' in nome.split('/'):
                            erros.append(f'{nome}: caminho inseguro')
                            continue
                        membro = pacote.getmember(nome)
                        if membro.issym() or membro.islnk():
                            erros.append(f'{nome}: link ignorado')
                            continue
                        if sem_pastas:
                            if not membro.isfile():
                                continue   ## pasta: nada a extrair neste modo
                            origem = pacote.extractfile(membro)
                            if origem is None:
                                continue
                            alvo = self.caminho_unico(caminho_base, os.path.basename(membro.name))
                            with open(alvo, 'wb') as saida:
                                saida.write(origem.read())
                        else:
                            pacote.extract(membro, path=caminho_base)
                        extraidos += 1
        except Exception as erro:
            erros.append(str(erro))
        return extraidos, erros

    ## Extrai só o arquivo (sem pastas) na pasta de origem do compactado
    def extrair_arquivo(self, item):
        nomes = self.obter_nomes_selecionados()
        if nomes:
            extraidos, erros = self.extrair_selecionados(
                self.pasta_origem, nomes, sem_pastas=True)
            self.informar_resultado(extraidos, erros, self.pasta_origem.get_path())

    ## Evita sobrescrever: acrescenta " (n)" se o nome já existir no destino
    def caminho_unico(self, pasta, nome):
        alvo = os.path.join(pasta, nome)
        if not os.path.exists(alvo):
            return alvo
        base, ext = os.path.splitext(nome)
        contador = 1
        while True:
            candidato = os.path.join(pasta, f'{base} ({contador}){ext}')
            if not os.path.exists(candidato):
                return candidato
            contador += 1

    ## Diálogo com o resultado da extração
    def informar_resultado(self, extraidos, erros, caminho):
        mensagem = f'{extraidos} item(ns) extraído(s) em:\n{caminho}'
        if erros:
            mensagem += '\n\nAvisos:\n' + '\n'.join(erros[:10])
        dialogo = Gtk.MessageDialog(
            transient_for=self.janela_painel,
            message_type=Gtk.MessageType.WARNING if erros else Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text='Extração concluída')
        dialogo.format_secondary_text(mensagem)
        dialogo.run()
        dialogo.destroy()

    ## Exibe o tamanho formatado na célula
    def renderizar_tamanho(self, coluna, renderizador, modelo, iterador, dados):
        tamanho = modelo.get_value(iterador, 1)
        renderizador.set_property('text', self.formatar_tamanho(tamanho))

    ## Filtro da busca: no CSV varre todas as colunas; no compactado, só o nome
    def filtrar_linhas(self, modelo, iterador, dados):
        if not self.termo_busca:
            return True
        if self.modo_csv:
            return any(self.termo_busca in str(modelo.get_value(iterador, i)).lower()
                       for i in range(modelo.get_n_columns()))
        return self.termo_busca in modelo.get_value(iterador, 0).lower()

    ## Digitação na busca: filtra a tabela ou destaca no texto
    def ao_alterar_busca(self, entrada):
        termo = entrada.get_text()
        if self.modo_tabela:
            self.termo_busca = termo.lower()
            self.modelo_filtro.refilter()
            unidade = 'linhas' if self.modo_csv else 'itens'
            self.rotulo_contagem.set_text(f'{len(self.modelo_filtro)} {unidade}')
        else:
            total = self.destacar_ocorrencias(termo)
            self.rotulo_contagem.set_text(f'{total} ocorrências' if termo else '')

    ## Enter: pula para a próxima ocorrência no texto
    def ao_acionar_busca(self, entrada):
        if self.modo_tabela:
            return
        termo = entrada.get_text()
        if not termo:
            return
        buffer_texto = self.buffer_texto
        ## Continua a partir do fim da seleção atual
        cursor = buffer_texto.get_iter_at_mark(buffer_texto.get_selection_bound())
        achado = cursor.forward_search(termo, Gtk.TextSearchFlags.CASE_INSENSITIVE, None)
        if not achado:  ## dá a volta pelo início
            achado = buffer_texto.get_start_iter().forward_search(
                termo, Gtk.TextSearchFlags.CASE_INSENSITIVE, None)
        if achado:
            ini, fim = achado
            buffer_texto.select_range(ini, fim)
            self.visualizador.scroll_to_iter(ini, 0.2, False, 0.0, 0.0)

    ## Pinta todas as ocorrências de amarelo e devolve a contagem
    def destacar_ocorrencias(self, termo):
        buffer_texto = self.buffer_texto
        buffer_texto.remove_tag(self.marca_busca,
                                buffer_texto.get_start_iter(), buffer_texto.get_end_iter())
        if not termo:
            return 0
        ocorrencias = 0
        posicao = buffer_texto.get_start_iter()
        while True:
            achado = posicao.forward_search(termo, Gtk.TextSearchFlags.CASE_INSENSITIVE, None)
            if not achado:
                break
            ini, fim = achado
            buffer_texto.apply_tag(self.marca_busca, ini, fim)
            ocorrencias += 1
            posicao = fim
        return ocorrencias

    ## Atalhos: Ctrl+F foca a busca; Alt+Z quebra linhas; Esc limpa a busca ou fecha
    def ao_pressionar_tecla(self, janela, evento):
        tecla = evento.keyval
        if tecla == Gdk.keyval_from_name('Escape'):
            if self.entrada_busca.get_text():
                self.entrada_busca.set_text('')
            else:
                janela.destroy()
            return True
        if evento.state & Gdk.ModifierType.CONTROL_MASK and tecla in (
                Gdk.keyval_from_name('f'), Gdk.keyval_from_name('F')):
            self.entrada_busca.grab_focus()
            return True
        if evento.state & Gdk.ModifierType.MOD1_MASK and tecla in (
                Gdk.keyval_from_name('z'), Gdk.keyval_from_name('Z')):
            if not self.modo_tabela:
                self.botao_quebra.set_active(not self.botao_quebra.get_active())
            return True
        return False

    ## Alterna a quebra de linha (estilo Alt+Z do VSCode)
    def ao_alternar_quebra(self, botao):
        modo = Gtk.WrapMode.WORD_CHAR if botao.get_active() else Gtk.WrapMode.NONE
        self.visualizador.set_wrap_mode(modo)

    ## Limpa a referência ao fechar pelo X
    def ao_destruir_janela(self, janela):
        self.janela_painel = None
