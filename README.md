# Sistema de Gestão para Barbearias

Sistema independente de agendamento e operação de barbearias. O frontend usa React, TypeScript, Create React App, React Router, Axios e Tailwind CSS. A API usa Django REST Framework, SimpleJWT e Django Filters, com PostgreSQL e atualizações de agenda em tempo real por Channels/Daphne. Cada cliente, serviço, equipe e reserva pertence a uma barbearia identificada por slug.

## O que já funciona

- Cadastro de barbearias, serviços, equipe e horários pelo Django Admin.
- Consulta pública da barbearia e de serviços ativos.
- Consulta de horários disponíveis por data e serviço.
- Criação de reserva com nome e WhatsApp; CPF é opcional.
- Conta do cliente com senha para acompanhar os próprios horários e histórico.
- Validação de funcionamento, jornada do barbeiro e conflitos de reserva no servidor.
- Interface responsiva em português para celular e desktop.
- Painel administrativo para cadastrar barbeiros, criar acessos individuais, redefinir senhas e ativar/desativar profissionais.
- Agenda da equipe com filtro por data/status, busca de clientes e confirmação dos atendimentos; cada barbeiro acessa apenas a própria agenda.
- Registro manual de pagamentos em Pix, cartão, cheque, dinheiro ou cartão fidelidade, incluindo cálculo do troco.
- Cartão fidelidade: a cada 10 atendimentos pagos, o cliente recebe um corte grátis para resgatar.
- Área do cliente com próximos horários, histórico de serviços, barbeiro, pagamento e progresso da fidelidade.
- Atualização em tempo real da disponibilidade e da agenda quando uma reserva ou mudança de estado é feita.
- Dados fictícios locais para testar o agendamento.

O painel registra a forma de pagamento informada pela equipe; ele não confirma Pix automaticamente nem processa pagamentos com cartão. Estoque e notificações por WhatsApp/SMS ainda não estão implementados. O acesso do cliente usa senha, sem verificação por SMS nesta versão.

## Recursos profissionais e planos

- Vitrine pública responsiva com identidade visual preta e dourada, serviço em destaque, preços, equipe e avaliações.
- Área do cliente com agenda, histórico e cartão fidelidade numerado de 1 a 10; cada corte realizado mostra a data e o serviço.
- Avaliação de 1 a 5 estrelas após o atendimento concluído, com nota média visível no perfil do barbeiro.
- Painel do dono com visão geral, equipe, agenda e configuração de preços e serviço em destaque. Cada barbeiro acessa somente a própria agenda e desempenho; cada cliente acessa somente a própria conta.
- Assinaturas independentes para cada barbearia: teste de 7 dias, 6 meses, 1 ano e 3 anos. O administrador da plataforma define preços e chave Pix.
- Pagamento de assinatura: com o Mercado Pago configurado, o Pix é confirmado pelo webhook após validação na API e uma chave de ativação de uso único chega por e-mail. Sem `MERCADOPAGO_ACCESS_TOKEN`, o checkout mantém o Pix manual e a administração confirma o recebimento.
- O painel do dono mostra o contador de expiração somente nos últimos 7 dias de um plano pago. Quando o acesso expira, a barbearia é direcionada à tela de renovação.

No ambiente local, o acesso à plataforma é liberado ao usuário marcado como superusuário Django. Configure a chave Pix em `http://localhost:3000/plataforma`. Os preços dos planos são configurados nessa mesma tela e exibidos no site a partir dos valores salvos no backend. O teste gratuito dura 7 dias e inicia automaticamente no cadastro.

Para confirmação automática, configure `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_WEBHOOK_SECRET` e `MERCADOPAGO_WEBHOOK_URL` no `.env`. A API do Mercado Pago não usa certificado mTLS. Sem o Access Token, o checkout usa o Pix manual.

As fotos locais da vitrine são de [Kawê Rodrigues](https://unsplash.com/photos/a-man-cutting-another-mans-hair-in-a-salon-JsiH9gv73n0) e [Redd Francisco](https://unsplash.com/photos/a-man-getting-his-hair-cut-by-a-hair-stylist-PDDvMlScofU), com crédito também exibido na página. Ambas são disponibilizadas sob a [licença Unsplash](https://unsplash.com/license).

## Rodar localmente com Docker

1. Na raiz, copie `.env.example` para `.env` e ajuste os valores locais: `Copy-Item .env.example .env`.
2. Inicie os serviços com `docker compose up --build`.
3. Crie o administrador: `docker compose exec backend python manage.py createsuperuser`.
4. Cadastre sua barbearia, os horários comerciais, serviços, usuário de barbeiro, vínculo de equipe e jornadas em `http://localhost:8000/admin/`.
5. Acesse a interface em `http://localhost:8080/`.
6. A equipe entra em `http://localhost:8080/painel/login` com o usuário Django e o slug da barbearia.

Para preparar dados locais fictícios, execute `docker compose exec backend python manage.py seed_local`. A Barbearia MDM ficará disponível em `http://localhost:8080/barbearia/barbearia-mdm` ou `http://localhost:8080/?barbearia=barbearia-mdm`. O painel fica em `http://localhost:8080/painel/login?barbearia=barbearia-mdm`, e a área do cliente em `http://localhost:8080/cliente/login?barbearia=barbearia-mdm`.

No ambiente local, use `admin.mdm` / `AdminMdm123!` para o administrador, `rafael.mdm` / `RafaelMdm123!` para o barbeiro e o telefone `(11) 99999-0001` / `ClienteMdm123!` para o cliente. Essas credenciais são apenas para uso local.

Health check da API: `http://localhost:8000/api/health/`.

## Rodar sem Docker

Backend, a partir de `backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py seed_local
python manage.py runserver
```

Ao rodar sem Docker, `manage.py` carrega o `.env` da raiz. Para Gmail, use `smtp.gmail.com`, porta `587`, TLS, o endereço completo em `EMAIL_HOST_USER` e uma senha de app de 16 caracteres em `EMAIL_HOST_PASSWORD`. `DEFAULT_FROM_EMAIL` deve ser o mesmo endereço autenticado. O remetente usa `EMAIL_HOST_USER` se `DEFAULT_FROM_EMAIL` ficar vazio.

### Mercado Pago e Gmail SMTP

Copie `.env.example` para `.env` e preencha as credenciais privadas no servidor. Use o Access Token de produção `APP_USR-...` em `MERCADOPAGO_ACCESS_TOKEN`; não coloque esse token no frontend nem no Git. Localmente, `MERCADOPAGO_WEBHOOK_SECRET` e `MERCADOPAGO_WEBHOOK_URL` podem ficar vazios. Para enviar a chave de ativação pelo Gmail, ative a verificação em duas etapas na conta, crie uma senha de app de 16 caracteres e preencha `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` e, se desejar, `DEFAULT_FROM_EMAIL` com esse mesmo endereço.

Referências: [API Pix do Mercado Pago](https://www.mercadopago.com.br/developers/pt/docs/checkout-api-payments/integration-configuration/integrate-pix?scope=prod) e [configuração e assinatura de Webhooks](https://www.mercadopago.com.br/developers/en/docs/iset/additional-content/your-integrations/notifications/webhooks).

Com credenciais configuradas, use estes diagnósticos:

```powershell
cd backend
python manage.py testar_email_gmail destino@exemplo.com
python manage.py testar_pix_mp 1.00 destino@exemplo.com
```

O comando de e-mail envia uma mensagem real com uma chave fictícia. O comando Pix cria um pagamento real pendente no Mercado Pago para validar o token; ele não movimenta dinheiro até alguém pagar o QR Code. Não pague a cobrança de diagnóstico.

Frontend, a partir de `frontend/`:

```powershell
npm ci
npm run dev
```

O Create React App inicia em `http://localhost:3000`. A URL padrão da API é `http://localhost:8000/api/v1`; se precisar alterar, defina `REACT_APP_API_URL` antes de iniciar. Mantenha `CORS_ALLOWED_ORIGINS` incluindo a origem do frontend. O SQLite é usado somente quando `DATABASE_URL` não foi definido; para produção, use PostgreSQL.

## API pública inicial

- `GET /api/v1/public/shops/{slug}/`
- `GET /api/v1/public/shops/{slug}/availability/?service_id={id}&date=AAAA-MM-DD`
- `POST /api/v1/public/shops/{slug}/appointments/`
- `POST /api/v1/auth/token/` e `POST /api/v1/auth/token/refresh/`
- `GET /api/v1/staff/shops/{slug}/`
- `GET /api/v1/staff/shops/{slug}/appointments/?date=AAAA-MM-DD&status=booked&search=nome`
- `PATCH /api/v1/staff/shops/{slug}/appointments/{id}/status/`
- WebSocket público sem dados pessoais: `/ws/shops/{slug}/availability/`

Exemplo de corpo da reserva:

```json
{
  "service_id": 1,
  "starts_at": "2026-12-10T10:00:00-03:00",
  "barber_id": 1,
  "customer_name": "Ana Silva",
  "phone": "(11) 99999-9999",
  "cpf": ""
}
```

## Coolify e produção

- Conecte o repositório no Coolify e use o `docker-compose.yml` como serviço Compose.
- Configure domínio e HTTPS para o frontend e a API; defina `REACT_APP_API_URL` como a URL pública da API incluindo `/api/v1` e configure `CORS_ALLOWED_ORIGINS` com a origem pública do frontend. O endereço WebSocket é derivado da URL da API; configure `REACT_APP_WS_URL` somente se usar uma topologia diferente.
- Configure `DJANGO_SECRET_KEY` com segredo aleatório, `DJANGO_DEBUG=false`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` e `CSRF_TRUSTED_ORIGINS`.
- Configure no Coolify `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_WEBHOOK_SECRET` e `MERCADOPAGO_WEBHOOK_URL`. Cadastre no painel de desenvolvedores do Mercado Pago o webhook HTTPS `https://SEU_DOMINIO/api/v1/webhooks/mercadopago/` para o tópico de pagamentos e copie o segredo de assinatura para `MERCADOPAGO_WEBHOOK_SECRET`. O segredo é obrigatório em produção; a URL HTTPS é obrigatória quando o token do Mercado Pago estiver ativo.
- Configure `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=true`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (senha de app do Gmail) e `DEFAULT_FROM_EMAIL` igual ao endereço autenticado. O webhook consulta o pagamento na API oficial e, quando aprovado, dispara a chave por e-mail; no modo manual, a chave segue após a confirmação administrativa.
- Substitua as credenciais de exemplo; use serviço/volume PostgreSQL persistente e backups testados. Não exponha a porta do PostgreSQL publicamente.
- A camada Channels usa memória no Compose e funciona com uma instância Daphne. Para executar várias réplicas do backend, configure uma camada compartilhada, como Redis.
- O compose fornecido é uma base de desenvolvimento/primeira implantação. Antes de produção, configure estratégia segura de secrets, TLS, observabilidade, política de backup/restore e migrações em janela controlada.

## Repositório

O código está publicado em [Maicon308/BarbeariaMDM](https://github.com/Maicon308/BarbeariaMDM), com as branches `main` e `dev` alinhadas ao sistema local. O `.gitignore` exclui `.env`, bancos locais e dependências instaladas. Nunca envie credenciais reais para o repositório.

## Verificações

```powershell
cd backend
python manage.py check
python manage.py test
cd ..\frontend
npm ci
npm run build
```
