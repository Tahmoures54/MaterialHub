from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, SubmitField
from wtforms.validators import DataRequired, Email, Optional, Regexp, ValidationError
from models import User


TEAM_ROLE_CHOICES = [
    ("engineering", "Engineering"),
    ("purchase", "Procurement & Purchasing"),
    ("delivery", "Logistics & Delivery"),
    ("quality", "Quality Control"),
    ("warehouse", "Warehouse & Inventory"),
]


class AddUserForm(FlaskForm):
    new_full_name = StringField(
        "Full Name",
        validators=[DataRequired(message="Full name is required.")],
    )
    new_email = StringField(
        "Email",
        validators=[
            DataRequired(message="Email is required."),
            Email(message="Invalid email address."),
        ],
    )
    new_phone = StringField(
        "Phone",
        validators=[
            Optional(),
            Regexp(
                r"^\\+?[0-9]{9,15}$",
                message="Enter a valid phone number with country code.",
            ),
        ],
    )
    new_access_level = SelectField(
        "Department role",
        choices=TEAM_ROLE_CHOICES,
        validators=[DataRequired(message="Choose a department role.")],
    )
    add_user = SubmitField("Add team member")

    def validate_new_email(self, field):
        email = (field.data or "").strip().lower()
        if User.query.filter(User.company_email.ilike(email)).first():
            raise ValidationError(
                "This email is already registered. Use another email address."
            )
