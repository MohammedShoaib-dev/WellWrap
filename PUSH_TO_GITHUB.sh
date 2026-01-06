#!/bin/bash

# WellWrap GitHub Push Script
# Replace YOUR_USERNAME with your actual GitHub username

echo "🚀 WellWrap GitHub Push Script"
echo "================================"

# Check if username is provided
if [ -z "$1" ]; then
    echo "❌ Error: Please provide your GitHub username"
    echo "Usage: ./PUSH_TO_GITHUB.sh YOUR_USERNAME"
    echo "Example: ./PUSH_TO_GITHUB.sh johndoe"
    exit 1
fi

USERNAME=$1
REPO_URL="https://github.com/$USERNAME/WellWrap.git"

echo "📋 Repository URL: $REPO_URL"
echo "👤 GitHub Username: $USERNAME"
echo ""

# Add remote origin
echo "🔗 Adding remote repository..."
git remote add origin $REPO_URL

# Check if remote was added successfully
if [ $? -eq 0 ]; then
    echo "✅ Remote repository added successfully"
else
    echo "❌ Failed to add remote repository"
    echo "💡 Make sure you created the repository on GitHub first"
    exit 1
fi

# Set main branch
echo "🌿 Setting main branch..."
git branch -M main

# Push to GitHub
echo "📤 Pushing code to GitHub..."
git push -u origin main

if [ $? -eq 0 ]; then
    echo ""
    echo "🎉 SUCCESS! WellWrap has been pushed to GitHub!"
    echo "🔗 Your repository: https://github.com/$USERNAME/WellWrap"
    echo "📱 You can now view it on your GitHub profile"
else
    echo "❌ Failed to push to GitHub"
    echo "💡 Make sure:"
    echo "   1. You created the repository on GitHub"
    echo "   2. Your GitHub credentials are set up"
    echo "   3. You have internet connection"
fi