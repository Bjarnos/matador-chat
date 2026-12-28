from . import api
from .core import Core


class SelfBot(Core):
    """A user account. Sign in with `matador.api.Auth.login`, or pass a token.

    **Matador's terms say that accounts for bots are made in the developer portal.**
    Automating a normal account can get it banned, we are not responsible for this.
    """

    messages: api.UserMessages
    channels: api.UserChannels
    invites: api.UserInvites
    servers: api.UserServers
    files: api.UserFiles
    auth: api.Auth
    account: api.UserAccount
    links: api.Links
    people: api.UserPeople
    interactions: api.Forms
    posts: api.UserPosts
    discover: api.Discover
    github: api.Github
    apps: api.Apps
    oauth: api.OAuth
    admin: api.Admin

    def __init__(self, token=None, **options):
        super().__init__(token, **options)
        self.messages = api.UserMessages(self.http)
        self.channels = api.UserChannels(self.http)
        self.invites = api.UserInvites(self.http)
        self.servers = api.UserServers(self.http)
        self.files = api.UserFiles(self.http)
        self.auth = api.Auth(self.http)
        self.account = api.UserAccount(self.http)
        self.links = api.Links(self.http)
        self.people = api.UserPeople(self.http)
        self.interactions = api.Forms(self.http)
        self.posts = api.UserPosts(self.http)
        self.discover = api.Discover(self.http)
        self.github = api.Github(self.http)
        self.apps = api.Apps(self.http)
        self.oauth = api.OAuth(self.http)
        self.admin = api.Admin(self.http)

    async def me(self):
        """Get the signed-in user."""
        return await self.account.me()
