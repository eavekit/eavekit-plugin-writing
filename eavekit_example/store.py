from sqlalchemy import Column, Integer, MetaData, String, Table

meta = MetaData()
items = Table("example_items", meta, Column("id", Integer, primary_key=True), Column("owner", Integer, nullable=False), Column("text", String(200), nullable=False))
