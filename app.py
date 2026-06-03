from flask import Flask, render_template, request, redirect
from werkzeug.utils import secure_filename
from flask_mysqldb import MySQL
import boto3
app = Flask(__name__)

import os

app.config['MYSQL_HOST'] = os.getenv('MYSQL_HOST')
app.config['MYSQL_USER'] = os.getenv('MYSQL_USER')
app.config['MYSQL_PASSWORD'] = os.getenv('MYSQL_PASSWORD')
app.config['MYSQL_DB'] = os.getenv('MYSQL_DB')
app.config['MYSQL_PORT'] = int(os.getenv('MYSQL_PORT', 18354))

mysql = MySQL(app)
iam = boto3.client('iam')
s3 = boto3.client('s3')
@app.route('/', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form['email']
        password = request.form['password']

        cur = mysql.connection.cursor()

        cur.execute(
            "SELECT * FROM users WHERE email=%s AND password=%s",
            (email, password)
        )

        user = cur.fetchone()

        cur.close()

        if user:

            if user[4] == "Admin":

                cur = mysql.connection.cursor()

                cur.execute("SELECT * FROM users")

                users = cur.fetchall()

                cur.close()

                return redirect('/admin')

            elif user[4] == "Developer":

                cur = mysql.connection.cursor()

                cur.execute(
                    "SELECT name FROM users WHERE role='Developer'"
                )

                developers = cur.fetchall()

                cur.close()

                return render_template(
                "developer_dashboard.html",
                 developers=developers
                )

            elif user[4] == "Employee":

                cur = mysql.connection.cursor()

                cur.execute(
                    "SELECT name FROM users WHERE role='Employee'"
                )

                employees = cur.fetchall()

                cur.close()

                return render_template(
                "employee_dashboard.html",
                employees=employees
                )
        else:
            return "Invalid Login"

    return render_template('login.html')
@app.route('/add_user', methods=['GET', 'POST'])
def add_user():

    if request.method == 'POST':

        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']

        cur = mysql.connection.cursor()

        cur.execute(
            """
            INSERT INTO users(name,email,password,role,status)
            VALUES(%s,%s,%s,%s,%s)
            """,
            (name,email,password,role,'Active')
        )
        # Create IAM User in AWS
        aws_username = name.replace(" ", "")

        iam.create_user(
            UserName=aws_username
        )
        if role == "Admin":
            iam.add_user_to_group(
                GroupName="Admin",
                UserName=name.replace(" ","")
            )

        elif role == "Developer":
            iam.add_user_to_group(
                GroupName="Developer",
                UserName=name.replace(" ","")
            )

        elif role == "Employee":
            iam.add_user_to_group(
                GroupName="Employee",
                UserName=name.replace(" ","")
            )
        cur.execute(
    """
    INSERT INTO audit_logs(username, action_performed) VALUES(%s,%s)
    """,
        ("Admin", f"Created user {name}")  
        )

        mysql.connection.commit()
        cur.close()

        return redirect('/admin')

    return render_template('add_user.html')

@app.route('/admin')
def admin_dashboard():

    cur = mysql.connection.cursor()

    cur.execute("SELECT * FROM users")

    users = cur.fetchall()

    cur.close()

    return render_template(
        "admin_dashboard.html",
        users=users
    )
@app.route('/audit_logs')
def audit_logs():

    cur = mysql.connection.cursor()

    cur.execute("SELECT * FROM audit_logs ORDER BY id DESC")

    logs = cur.fetchall()

    cur.close()

    return render_template(
        'audit_logs.html',
        logs=logs
    )   

@app.route('/users')
def users():

    cur = mysql.connection.cursor()

    cur.execute("SELECT * FROM users")

    users = cur.fetchall()

    cur.close()

    return render_template(
        'users.html',
        users=users
    ) 

@app.route('/roles')
def roles():
    return render_template('roles.html')


@app.route('/s3_storage')
def s3_storage():

    bucket_name = "iam-project-storage-dd"

    response = s3.list_objects_v2(
        Bucket=bucket_name
    )

    files = []

    if 'Contents' in response:

        for obj in response['Contents']:

            file_name = obj['Key']

            url = s3.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': bucket_name,
                    'Key': file_name
                },
                ExpiresIn=3600
            )

            files.append({
                "name": file_name,
                "url": url
            })

    return render_template(
        's3_storage.html',
        files=files,
        bucket_name=bucket_name
    )

@app.route('/upload_file', methods=['POST'])
def upload_file():

    uploaded_file = request.files['file']

    if uploaded_file:

        filename = secure_filename(
            uploaded_file.filename
        )

        s3.upload_fileobj(
            uploaded_file,
            "iam-project-storage-dd",
            filename
        )

    return redirect('/s3_storage')

@app.route('/delete_user/<int:id>')
def delete_user(id):

    cur = mysql.connection.cursor()

    cur.execute(
        "SELECT name FROM users WHERE id=%s",
        (id,)
    )

    user = cur.fetchone()

    aws_username = user[0].replace(" ", "")

    try:

        groups = iam.list_groups_for_user(
            UserName=aws_username
        )

        for group in groups['Groups']:

            iam.remove_user_from_group(
                GroupName=group['GroupName'],
                UserName=aws_username
            )

        iam.delete_user(
            UserName=aws_username
        )

    except Exception as e:
        print("AWS Error:", e)

    cur.execute(
        """
        INSERT INTO audit_logs(username, action_performed)
        VALUES(%s,%s)
        """,
        ("Admin", f"Deleted user {user[0]}")
    )

    cur.execute(
        "DELETE FROM users WHERE id=%s",
        (id,)
    )

    mysql.connection.commit()

    cur.close()

    return redirect('/users')
if __name__ == '__main__':
    app.run(debug=True)