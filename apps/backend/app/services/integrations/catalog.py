from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


AuthType = Literal["oauth", "apikey"]
Category = Literal["AI", "Social media", "Communication"]
FieldType = Literal["text", "textarea", "select"]


@dataclass(frozen=True)
class IntegrationField:
    name: str
    label: str
    type: FieldType = "text"
    required: bool = False
    options: tuple[str, ...] = ()
    default: str | None = None
    placeholder: str | None = None


@dataclass(frozen=True)
class IntegrationAction:
    key: str
    label: str
    description: str
    fields: tuple[IntegrationField, ...] = ()


@dataclass(frozen=True)
class IntegrationProvider:
    id: str
    name: str
    company: str
    description: str
    category: Category
    auth_type: AuthType
    icon: str
    docs_url: str
    scopes: tuple[str, ...] = ()
    authorize_url: str | None = None
    token_url: str | None = None
    actions: tuple[IntegrationAction, ...] = ()
    triggers: tuple[IntegrationAction, ...] = ()


TEXT = "text"
TEXTAREA = "textarea"
SELECT = "select"

_openai_actions = (
    IntegrationAction(
        "chat_completion",
        "Send chat completion",
        "Run a prompt against an OpenAI model and return the assistant reply.",
        (
            IntegrationField("prompt", "Prompt", TEXTAREA, True, placeholder="Ask something…"),
            IntegrationField(
                "model",
                "Model",
                SELECT,
                options=("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"),
                default="gpt-4o-mini",
            ),
        ),
    ),
)

_gmail_actions = (
    IntegrationAction(
        "send_email",
        "Send email",
        "Send an email from the connected Gmail account.",
        (
            IntegrationField("to", "To", TEXT, True, placeholder="person@example.com"),
            IntegrationField("subject", "Subject", TEXT, True),
            IntegrationField("body", "Message", TEXTAREA, True),
        ),
    ),
)

_facebook_actions = (
    IntegrationAction(
        "publish_page_post",
        "Publish page post",
        "Publish a post to a Facebook Page the connected account manages.",
        (
            IntegrationField("message", "Message", TEXTAREA, True),
            IntegrationField("page_id", "Page ID", TEXT, True, placeholder="1234567890"),
        ),
    ),
)

_instagram_actions = (
    IntegrationAction(
        "publish_media",
        "Publish media",
        "Publish an image or video post to an Instagram account.",
        (
            IntegrationField("image_url", "Image URL", TEXT, True),
            IntegrationField("caption", "Caption", TEXTAREA),
            IntegrationField("account_id", "Account ID", TEXT, True, placeholder="17841400000000000"),
        ),
    ),
)

_tiktok_actions = (
    IntegrationAction(
        "publish_video",
        "Publish video",
        "Publish a video to a TikTok account.",
        (
            IntegrationField("video_url", "Video URL", TEXT, True),
            IntegrationField("caption", "Caption", TEXTAREA),
            IntegrationField("account_id", "Account ID", TEXT, True),
        ),
    ),
)

_whatsapp_actions = (
    IntegrationAction(
        "send_message",
        "Send WhatsApp message",
        "Send a text message through WhatsApp Business Cloud.",
        (
            IntegrationField("phone_number", "To", TEXT, True, placeholder="15551234567"),
            IntegrationField("message", "Message", TEXTAREA, True),
            IntegrationField("phone_number_id", "Phone number ID", TEXT, True),
        ),
    ),
)

_linkedin_actions = (
    IntegrationAction(
        "create_post",
        "Create post",
        "Create a post on a LinkedIn profile the connected account manages.",
        (
            IntegrationField("text", "Post text", TEXTAREA, True),
            IntegrationField("author", "Author URN", TEXT, True, placeholder="urn:li:person:…"),
        ),
    ),
)

_x_actions = (
    IntegrationAction(
        "create_post",
        "Create post",
        "Post a message from the connected X account.",
        (
            IntegrationField("text", "Post text", TEXTAREA, True, placeholder="What's happening?"),
        ),
    ),
)

_slack_actions = (
    IntegrationAction(
        "post_message",
        "Post message",
        "Post a message to a Slack channel.",
        (
            IntegrationField("channel", "Channel", TEXT, True, placeholder="#general or C123456"),
            IntegrationField("text", "Message", TEXTAREA, True),
        ),
    ),
)

_discord_actions = (
    IntegrationAction(
        "send_message",
        "Send message",
        "Send a message to a Discord channel.",
        (
            IntegrationField("channel_id", "Channel ID", TEXT, True),
            IntegrationField("message", "Message", TEXTAREA, True),
        ),
    ),
)

_new_message = IntegrationAction(
    "new_message",
    "New message",
    "Runs when a new message arrives in the connected inbox or channel.",
)
_new_mention = IntegrationAction(
    "new_mention",
    "New mention",
    "Runs when the connected account receives a mention.",
)
_new_comment = IntegrationAction(
    "new_comment",
    "New comment",
    "Runs when the connected account receives a comment.",
)

_catalog: tuple[IntegrationProvider, ...] = (
    IntegrationProvider(
        "openai",
        "OpenAI",
        "OpenAI",
        "Use an OpenAI model to summarize, draft, or transform workflow text.",
        "AI",
        "apikey",
        "Bot",
        "https://platform.openai.com/docs/api-reference",
        actions=_openai_actions,
    ),
    IntegrationProvider(
        "gmail",
        "Gmail",
        "Google",
        "Send email from Gmail and react to new inbox messages.",
        "Communication",
        "oauth",
        "Mail",
        "https://developers.google.com/gmail/api/guides",
        scopes=(
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.readonly",
        ),
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        actions=_gmail_actions,
        triggers=(_new_message,),
    ),
    IntegrationProvider(
        "facebook",
        "Facebook",
        "Meta",
        "Publish to Facebook Pages and monitor page activity.",
        "Social media",
        "oauth",
        "Facebook",
        "https://developers.facebook.com/docs/facebook-login/",
        scopes=("pages_show_list", "pages_read_engagement", "pages_manage_posts"),
        authorize_url="https://www.facebook.com/v19.0/dialog/oauth",
        token_url="https://graph.facebook.com/v19.0/oauth/access_token",
        actions=_facebook_actions,
        triggers=(_new_mention,),
    ),
    IntegrationProvider(
        "instagram",
        "Instagram",
        "Meta",
        "Publish media and monitor comments on a professional Instagram account.",
        "Social media",
        "oauth",
        "Instagram",
        "https://developers.facebook.com/docs/instagram-platform",
        scopes=("instagram_basic", "instagram_content_publish", "pages_show_list"),
        authorize_url="https://www.facebook.com/v19.0/dialog/oauth",
        token_url="https://graph.facebook.com/v19.0/oauth/access_token",
        actions=_instagram_actions,
        triggers=(_new_comment,),
    ),
    IntegrationProvider(
        "tiktok",
        "TikTok",
        "TikTok",
        "Publish video content and monitor comments on TikTok.",
        "Social media",
        "oauth",
        "Video",
        "https://developers.tiktok.com/doc/integrate-user-access",
        scopes=("user.info.basic", "video.upload", "video.list"),
        authorize_url="https://www.tiktok.com/v2/auth/authorize/",
        token_url="https://open.tiktokapi.com/oauth/access_token",
        actions=_tiktok_actions,
        triggers=(_new_comment,),
    ),
    IntegrationProvider(
        "whatsapp",
        "WhatsApp",
        "Meta",
        "Send WhatsApp Business messages and receive new message events.",
        "Communication",
        "oauth",
        "MessageCircle",
        "https://developers.facebook.com/docs/whatsapp/cloud/api",
        scopes=("whatsapp_business_messaging",),
        authorize_url="https://www.facebook.com/v19.0/dialog/oauth",
        token_url="https://graph.facebook.com/v19.0/oauth/access_token",
        actions=_whatsapp_actions,
        triggers=(_new_message,),
    ),
    IntegrationProvider(
        "linkedin",
        "LinkedIn",
        "LinkedIn",
        "Create posts and monitor activity on a LinkedIn profile.",
        "Social media",
        "oauth",
        "Linkedin",
        "https://learn.microsoft.com/en-us/linkedin/multipart/api/overview",
        scopes=("openid", "profile", "w_member_social"),
        authorize_url="https://www.linkedin.com/oauth/v2/authorization",
        token_url="https://www.linkedin.com/oauth/v2/accessToken",
        actions=_linkedin_actions,
        triggers=(_new_mention,),
    ),
    IntegrationProvider(
        "x",
        "X / Twitter",
        "X Corp.",
        "Post to X and monitor mentions and replies.",
        "Social media",
        "oauth",
        "X",
        "https://developer.x.com/en/docs/x-api",
        scopes=("tweet.read", "tweet.write", "users.read", "offline.access"),
        authorize_url="https://twitter.com/i/oauth2/authorize",
        token_url="https://api.x.com/2/oauth2/token",
        actions=_x_actions,
        triggers=(_new_mention,),
    ),
    IntegrationProvider(
        "slack",
        "Slack",
        "Salesforce",
        "Post messages to Slack channels and react to new channel activity.",
        "Communication",
        "oauth",
        "Slack",
        "https://api.slack.com/apps",
        scopes=("chat:write", "channels:read", "users:read"),
        authorize_url="https://slack.com/oauth/v2/authorize",
        token_url="https://slack.com/api/oauth.v2.access",
        actions=_slack_actions,
        triggers=(_new_message,),
    ),
    IntegrationProvider(
        "discord",
        "Discord",
        "Discord",
        "Send messages to Discord channels and monitor new messages.",
        "Communication",
        "oauth",
        "Discord",
        "https://discord.com/developers/applications",
        scopes=("identify", "guilds", "channels:read"),
        authorize_url="https://discord.com/oauth2/authorize",
        token_url="https://discord.com/api/oauth2/token",
        actions=_discord_actions,
        triggers=(_new_message,),
    ),
)

_PROVIDERS_BY_ID = {provider.id: provider for provider in _catalog}


def get_provider(provider_id: str) -> IntegrationProvider:
    try:
        return _PROVIDERS_BY_ID[provider_id]
    except KeyError as exc:
        raise LookupError(f"Unknown integration provider: {provider_id}") from exc


def get_action(provider: IntegrationProvider, action_key: str, *, kind: Literal["action", "trigger"]) -> IntegrationAction:
    actions = provider.actions if kind == "action" else provider.triggers
    for action in actions:
        if action.key == action_key:
            return action
    raise ValueError(f"Unknown {kind} {action_key!r} for provider {provider.id!r}")


def _field_dict(field: IntegrationField) -> dict[str, object]:
    return {
        "name": field.name,
        "label": field.label,
        "type": field.type,
        "required": field.required,
        "options": list(field.options),
        "default": field.default,
        "placeholder": field.placeholder,
    }


def _action_dict(action: IntegrationAction, kind: Literal["action", "trigger"]) -> dict[str, object]:
    return {
        "key": action.key,
        "label": action.label,
        "description": action.description,
        "kind": kind,
        "fields": [_field_dict(field) for field in action.fields],
    }


def provider_to_dict(provider: IntegrationProvider) -> dict[str, object]:
    return {
        "id": provider.id,
        "name": provider.name,
        "company": provider.company,
        "description": provider.description,
        "category": provider.category,
        "authType": provider.auth_type,
        "icon": provider.icon,
        "docsUrl": provider.docs_url,
        "scopes": list(provider.scopes),
        "authorizeUrl": provider.authorize_url,
        "tokenUrl": provider.token_url,
        "actions": [_action_dict(action, "action") for action in provider.actions],
        "triggers": [_action_dict(action, "trigger") for action in provider.triggers],
    }


def catalog_to_dict() -> list[dict[str, object]]:
    return [provider_to_dict(provider) for provider in _catalog]