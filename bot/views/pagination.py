import discord
import math

class PaginationView(discord.ui.View):
    def __init__(self, get_page, total_items: int, per_page: int = 10):
        super().__init__(timeout=300)
        self.get_page = get_page
        self.total_items = total_items
        self.per_page = per_page
        self.current_page = 1
        self.max_pages = math.ceil(total_items / per_page) or 1
        
        self.update_buttons()

    def update_buttons(self):
        self.prev_button.disabled = self.current_page <= 1
        self.next_button.disabled = self.current_page >= self.max_pages
        self.page_indicator.label = f"Page {self.current_page}/{self.max_pages}"

    @discord.ui.button(label="Prev", style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page -= 1
        self.update_buttons()
        embed = await self.get_page(self.current_page)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Page 1/1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page_indicator(self, interaction: discord.Interaction, button: discord.ui.Button):
        pass

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page += 1
        self.update_buttons()
        embed = await self.get_page(self.current_page)
        await interaction.response.edit_message(embed=embed, view=self)
