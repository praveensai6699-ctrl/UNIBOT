import click
from app import create_app
from app.models import User
from app.services.seed import seed_database
from app.services.migrations import migrate_schema
from app.services.nlp_service import nlp_service
from extensions import db

app = create_app()

@app.cli.command("init-db")
def init_db():
    import os
    os.makedirs(app.instance_path, exist_ok=True)
    db.create_all(); migrate_schema(); seed_database(); nlp_service.refresh(); click.echo("Database initialized with clearly labelled sample knowledge-base data.")

@app.cli.command("create-admin")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
def create_admin(name, email, password):
    db.create_all(); migrate_schema()
    if User.query.filter_by(email=email.lower()).first(): raise click.ClickException("That email already exists.")
    user = User(name=name, email=email.lower(), role="admin"); user.set_password(password); db.session.add(user); db.session.commit(); click.echo("Administrator created.")

if __name__ == "__main__":
    with app.app_context():
        import os
        os.makedirs(app.instance_path, exist_ok=True)
        db.create_all(); migrate_schema(); seed_database(); nlp_service.refresh()
    app.run(debug=True, port=5000)
